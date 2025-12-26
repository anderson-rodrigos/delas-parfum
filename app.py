import streamlit as st
import sqlite3
import pandas as pd
from datetime import date, datetime, timedelta

# --- CONFIGURAÇÃO DA PÁGINA ---
st.set_page_config(
    page_title="DELAS PARFUM - GESTÃO DE VENDAS",
    layout="wide",
    page_icon="🌹"
)

# --- CSS PARA SUBIR AS TELAS (REDUZIR PADDING SUPERIOR) ---
st.markdown("""
    <style>
        .block-container {
            padding-top: 1rem;
            padding-bottom: 0rem;
        }
        h1, h2, h3 {
            margin-top: -1.5rem;
            text-transform: uppercase;
        }
        button p {
            text-transform: uppercase;
        }
    </style>
""", unsafe_allow_html=True)

# --- FUNÇÕES DE FORMATAÇÃO PADRONIZADA ---
def formatar_moeda(valor):
    """Formata valores para o padrão R$ #.##0,00."""
    try:
        return f"R$ {float(valor):,.2f}".replace(",", "v").replace(".", ",").replace("v", ".")
    except:
        return "R$ 0,00"

def formatar_data(data_val):
    """Formata datas para o padrão DD/MM/AAAA."""
    if not data_val or pd.isna(data_val):
        return "-"
    try:
        if isinstance(data_val, str):
            # Tenta converter string do SQLite (YYYY-MM-DD)
            dt = datetime.strptime(data_val.split(' ')[0], '%Y-%m-%d')
            return dt.strftime('%d/%m/%Y')
        return data_val.strftime('%d/%m/%Y')
    except:
        return str(data_val)

def txt(texto):
    """Garante que o texto esteja em MAIÚSCULO."""
    return str(texto).upper()

# --- FUNÇÕES DE BASE DE DADOS ---
def get_connection():
    return sqlite3.connect("loja_perfumes.db")

def atualizar_banco():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS produtos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo_barras TEXT UNIQUE,
            nome TEXT,
            marca TEXT,
            descricao TEXT,
            preco_custo REAL DEFAULT 0,
            preco_venda REAL DEFAULT 0,
            estoque_atual INTEGER DEFAULT 0,
            estoque_minimo INTEGER DEFAULT 5,
            preco_promocao REAL,
            data_inicio_promocao DATE,
            data_fim_promocao DATE
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS vendas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data_venda TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            valor_total_venda REAL,
            forma_pagamento TEXT,
            desconto_aplicado REAL DEFAULT 0
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS itens_venda (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            id_venda INTEGER,
            id_produto INTEGER,
            quantidade INTEGER,
            preco_unitario_momento REAL,
            subtotal REAL
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS entradas_nf (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            id_produto INTEGER,
            quantidade INTEGER,
            custo_unitario REAL,
            numero_nf TEXT,
            data_entrada DATE,
            data_registro TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ajustes_estoque (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            id_produto INTEGER,
            quantidade INTEGER,
            tipo_ajuste TEXT,
            motivo TEXT,
            data_ajuste TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

atualizar_banco()

def carregar_dados(query, params=()):
    conn = get_connection()
    try:
        df = pd.read_sql_query(query, conn, params=params)
    except:
        df = pd.DataFrame()
    conn.close()
    return df

def executar_sql(query, params=()):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(query, params)
    conn.commit()
    conn.close()

# --- LÓGICA DE NEGÓCIO ---
def calcular_preco_ativo(preco_venda, preco_promo, data_ini, data_fim):
    try:
        v_venda = float(preco_venda) if preco_venda is not None else 0.0
        v_promo = float(preco_promo) if (preco_promo is not None and not pd.isna(preco_promo)) else 0.0
    except:
        return preco_venda, False

    if v_promo <= 0:
        return v_venda, False
        
    hoje = date.today().isoformat()
    dentro_prazo = True
    if data_ini and not pd.isna(data_ini) and data_fim and not pd.isna(data_fim):
        if not (str(data_ini) <= hoje <= str(data_fim)):
            dentro_prazo = False
    elif data_ini and not pd.isna(data_ini):
         if hoje < str(data_ini):
             dentro_prazo = False
    elif data_fim and not pd.isna(data_fim):
        if hoje > str(data_fim):
            dentro_prazo = False
            
    if dentro_prazo and v_promo > 0:
        return v_promo, True
    return v_venda, False

# --- INTERFACE LATERAL (SIDEBAR) ---
try:
    st.sidebar.image("logo.png", use_container_width=True)
except:
    st.sidebar.markdown(f"# {txt('Delas Parfum')} 🌹")

if st.sidebar.button(txt("⚠️ Resetar Sistema (Limpar Cache)"), type="primary", use_container_width=True):
    st.session_state.clear()
    st.rerun()

st.sidebar.divider()
st.sidebar.markdown(f"### {txt('Navegação')}")

if "pagina_atual" not in st.session_state:
    st.session_state.pagina_atual = "📊 DASHBOARD"

opcoes_nav = [
    "📊 DASHBOARD", 
    "🔍 CONSULTA PRODUTO", 
    "🛒 PDV (CAIXA)", 
    "📦 ESTOQUE E PRODUTOS",
    "🛠️ AJUSTE DE ESTOQUE", 
    "📄 ENTRADA DE NF"
]

for opcao in opcoes_nav:
    estilo_botao = "primary" if st.session_state.pagina_atual == opcao else "secondary"
    if st.sidebar.button(txt(opcao), use_container_width=True, type=estilo_botao):
        st.session_state.pagina_atual = opcao
        if "produto_analise_id" in st.session_state:
            del st.session_state.produto_analise_id
        st.rerun()

pagina = st.session_state.pagina_atual

# --- PÁGINA 1: DASHBOARD ---
if pagina == "📊 DASHBOARD":
    st.title(f"📊 {txt('Painel de Vendas')}")
    st.subheader(f"📌 {txt('Resumo por Período')}")
    
    def buscar_resumo(filtro_sql):
        q = f"""
            SELECT 
                COALESCE(SUM(iv.quantidade), 0) as volume,
                COALESCE(SUM(v.valor_total_venda), 0) as liquido,
                COALESCE(SUM(v.desconto_aplicado), 0) as desconto
            FROM vendas v
            LEFT JOIN itens_venda iv ON v.id = iv.id_venda
            WHERE {filtro_sql}
        """
        return carregar_dados(q).iloc[0]

    dia = buscar_resumo("date(v.data_venda) = date('now')")
    mes = buscar_resumo("strftime('%Y-%m', v.data_venda) = strftime('%Y-%m', 'now')")
    ano = buscar_resumo("strftime('%Y', v.data_venda) = strftime('%Y', 'now')")

    c1, c2, c3 = st.columns(3)
    with c1:
        st.info(f"**{txt('Vendas de Hoje')}**")
        st.write(f"{txt('Peças')}: {int(dia['volume'])}")
        st.write(f"{txt('Bruto')}: {formatar_moeda(dia['liquido'] + dia['desconto'])}")
        st.write(f"{txt('Descontos')}: {formatar_moeda(dia['desconto'])}")
        st.markdown(f"**{txt('Líquido')}: {formatar_moeda(dia['liquido'])}**")
    with c2:
        st.info(f"**{txt('Vendas do Mês')}**")
        st.write(f"{txt('Peças')}: {int(mes['volume'])}")
        st.write(f"{txt('Bruto')}: {formatar_moeda(mes['liquido'] + mes['desconto'])}")
        st.write(f"{txt('Descontos')}: {formatar_moeda(mes['desconto'])}")
        st.markdown(f"**{txt('Líquido')}: {formatar_moeda(mes['liquido'])}**")
    with c3:
        st.info(f"**{txt('Vendas do Ano')}**")
        st.write(f"{txt('Peças')}: {int(ano['volume'])}")
        st.write(f"{txt('Bruto')}: {formatar_moeda(ano['liquido'] + ano['desconto'])}")
        st.write(f"{txt('Descontos')}: {formatar_moeda(ano['desconto'])}")
        st.markdown(f"**{txt('Líquido')}: {formatar_moeda(ano['liquido'])}**")

    st.divider()
    st.subheader(f"🧾 {txt('Histórico de Vendas (Hoje)')}")
    q_diaria = """
        SELECT 
            v.id as "ID",
            strftime('%H:%M', v.data_venda) as "HORA",
            v.forma_pagamento as "PAGAMENTO",
            SUM(iv.quantidade) as "PEÇAS",
            (v.valor_total_venda + v.desconto_aplicado) as "BRUTO",
            v.desconto_aplicado as "DESCONTO",
            v.valor_total_venda as "TOTAL LÍQUIDO"
        FROM vendas v
        LEFT JOIN itens_venda iv ON v.id = iv.id_venda
        WHERE date(v.data_venda) = date('now')
        GROUP BY v.id
        ORDER BY v.id DESC
    """
    df_dia = carregar_dados(q_diaria)
    if not df_dia.empty:
        # Formata strings para maiúsculo
        df_dia["PAGAMENTO"] = df_dia["PAGAMENTO"].apply(txt)
        for col in ["BRUTO", "DESCONTO", "TOTAL LÍQUIDO"]:
            df_dia[col] = df_dia[col].apply(formatar_moeda)
        st.dataframe(df_dia, use_container_width=True, hide_index=True)
    else:
        st.info(txt("Nenhuma venda realizada hoje."))

# --- PÁGINA 2: CONSULTA DETALHADA ---
elif pagina == "🔍 CONSULTA PRODUTO":
    st.title(f"🔍 {txt('Consulta de Produto')}")
    
    if "produto_analise_id" not in st.session_state:
        st.session_state.produto_analise_id = None

    def processar_selecao():
        if st.session_state.busca_selecao:
            st.session_state.produto_analise_id = st.session_state.busca_selecao.split(" | ")[0]
        else:
            st.session_state.produto_analise_id = None

    df_p = carregar_dados("SELECT id, nome, codigo_barras, preco_venda, preco_promocao, data_inicio_promocao, data_fim_promocao, estoque_atual FROM produtos")
    
    opcoes = []
    if not df_p.empty:
        for _, r in df_p.iterrows():
            p_f, is_p = calcular_preco_ativo(r['preco_venda'], r['preco_promocao'], r['data_inicio_promocao'], r['data_fim_promocao'])
            lbl = f"{r['id']} | {txt(r['nome'])} | {r['codigo_barras']} | {formatar_moeda(p_f)} | EST: {int(r['estoque_atual'])}"
            if is_p: lbl += " 🔥"
            opcoes.append(lbl)

    st.selectbox(
        txt("Escolha o produto para consulta:"), 
        opcoes, 
        index=None, 
        key="busca_selecao",
        on_change=processar_selecao,
        placeholder=txt("Digite para pesquisar (Nome, Código ou ID)...")
    )

    if st.session_state.produto_analise_id:
        id_p = st.session_state.produto_analise_id
        dados = carregar_dados("SELECT * FROM produtos WHERE id = ?", (id_p,)).iloc[0]
        custo = float(dados['preco_custo'] if dados['preco_custo'] else 0)
        venda = float(dados['preco_venda'])
        preco_atual, em_promo = calcular_preco_ativo(venda, dados['preco_promocao'], dados['data_inicio_promocao'], dados['data_fim_promocao'])
        lucro = preco_atual - custo
        margem = (lucro / preco_atual * 100) if preco_atual > 0 else 0
        
        st.divider()
        st.subheader(f"🏷️ {txt(dados['nome'])}")
        col_desc, col_marca = st.columns([2, 1])
        with col_desc:
            st.markdown(f"**{txt('Descrição')}:** {txt(dados['descricao']) if dados['descricao'] else txt('Não informada.')}")
        with col_marca:
            st.markdown(f"**{txt('Marca')}:** {txt(dados['marca']) if dados['marca'] else txt('Não informada.')}")
            
        st.write("")
        col_ind1, col_ind2, col_ind3, col_ind4 = st.columns(4)
        col_ind1.metric(txt("Estoque Disponível"), f"{int(dados['estoque_atual'])} UN")
        col_ind2.metric(txt("Custo Médio"), formatar_moeda(custo))
        if em_promo:
            col_ind3.metric(txt("Preço (PROMO 🔥)"), formatar_moeda(preco_atual), delta=f"{txt('Normal')}: {formatar_moeda(venda)}", delta_color="inverse")
        else:
            col_ind3.metric(txt("Preço de Venda"), formatar_moeda(preco_atual))
        col_ind4.metric(txt("Lucro Unitário"), formatar_moeda(lucro), f"{margem:.1f}% {txt('Margem')}")
        
        st.divider()
        hoje_dt = datetime.now()
        meses = [(hoje_dt - timedelta(days=i*30)).strftime('%Y-%m') for i in range(4, -1, -1)]
        df_hist = carregar_dados("""
            SELECT strftime('%Y-%m', v.data_venda) as mes, SUM(iv.quantidade) as total
            FROM itens_venda iv JOIN vendas v ON iv.id_venda = v.id
            WHERE iv.id_produto = ? AND v.data_venda >= date('now', '-5 months')
            GROUP BY mes ORDER BY mes ASC
        """, (id_p,))
        mapa = {m: 0 for m in meses}
        if not df_hist.empty:
            for _, r in df_hist.iterrows():
                if r['mes'] in mapa: mapa[r['mes']] = r['total']
        df_f = pd.DataFrame(list(mapa.items()), columns=['MÊS', 'QTD'])
        
        cg, cs = st.columns([2, 1])
        with cg:
            st.write(f"**{txt('Histórico de Saídas (Unidades)')}**")
            st.bar_chart(df_f.set_index('MÊS'))
        
        v_med = sum(list(mapa.values())[:4]) / 4
        cs.write(f"**{txt('Venda Média (Últimos 4 meses)')}:** {v_med:.1f}/MÊS")
        if v_med > 0:
            cob = int(dados['estoque_atual']) / (v_med / 30)
            cs.write(f"**{txt('Cobertura Estimada')}:** {cob:.0f} {txt('Dias')}")
            if cob < 15: st.error(txt("⚠️ Reposição Urgente!"))
        
        if st.button(txt("Limpar Consulta"), use_container_width=True):
            st.session_state.produto_analise_id = None
            st.rerun()

# --- PÁGINA 3: AJUSTE DE ESTOQUE ---
elif pagina == "🛠️ AJUSTE DE ESTOQUE":
    st.title(f"🛠️ {txt('Ajuste Manual de Estoque')}")
    st.markdown(txt("Use esta tela para correções, perdas ou brindes. Estes ajustes não afetam as vendas."))
    
    df_lista = carregar_dados("SELECT id, nome, codigo_barras, estoque_atual, preco_venda, preco_promocao, data_inicio_promocao, data_fim_promocao FROM produtos")
    
    opcoes = []
    if not df_lista.empty:
        for _, r in df_lista.iterrows():
            p_f, _ = calcular_preco_ativo(r['preco_venda'], r['preco_promocao'], r['data_inicio_promocao'], r['data_fim_promocao'])
            lbl = f"{r['id']} | {txt(r['nome'])} | {r['codigo_barras']} | {formatar_moeda(p_f)} | EST: {int(r['estoque_atual'])}"
            opcoes.append(lbl)

    if not df_lista.empty:
        with st.form("form_ajuste", clear_on_submit=True):
            c1, c2 = st.columns(2)
            sel_p = c1.selectbox(txt("Produto"), opcoes, index=None, placeholder=txt("Pesquisar produto..."))
            tipo_ajuste = c2.selectbox(txt("Tipo de Ajuste"), [txt("Entrada (Acerto)"), txt("Saída (Acerto/Perda)")], index=None)
            
            c3, c4 = st.columns(2)
            qtd_ajuste = c3.number_input(txt("Quantidade"), min_value=1, value=1)
            motivo = c4.text_input(txt("Motivo"), placeholder=txt("Ex: Perda, Brinde, Ajuste de Inventário..."))
            
            submitted = st.form_submit_button(txt("Confirmar Ajuste"), use_container_width=True)
            if submitted:
                if not sel_p or not tipo_ajuste or not motivo:
                    st.warning(txt("Por favor, preencha todos os campos."))
                else:
                    id_p = int(sel_p.split(" | ")[0])
                    dados_recentes = carregar_dados("SELECT estoque_atual FROM produtos WHERE id = ?", (id_p,)).iloc[0]
                    estoque_atual_db = int(dados_recentes['estoque_atual'])
                    
                    final_qtd = qtd_ajuste if "ENTRADA" in tipo_ajuste.upper() else -qtd_ajuste
                    novo_estoque = estoque_atual_db + final_qtd
                    
                    if novo_estoque < 0:
                        st.error(txt("O estoque não pode ficar negativo."))
                    else:
                        executar_sql("UPDATE produtos SET estoque_atual = ? WHERE id = ?", (novo_estoque, id_p))
                        executar_sql("INSERT INTO ajustes_estoque (id_produto, quantidade, tipo_ajuste, motivo) VALUES (?,?,?,?)", 
                                    (id_p, abs(qtd_ajuste), tipo_ajuste, motivo))
                        st.success(txt("Estoque atualizado com sucesso!"))
                        st.rerun()
                        
        st.subheader(f"📜 {txt('Histórico Recente de Ajustes')}")
        df_hist_aj = carregar_dados("""
            SELECT p.nome as PRODUTO, a.tipo_ajuste as TIPO, a.quantidade as QTD, a.motivo as MOTIVO, a.data_ajuste as DATA 
            FROM ajustes_estoque a 
            JOIN produtos p ON a.id_produto = p.id 
            ORDER BY a.data_ajuste DESC LIMIT 10
        """)
        if not df_hist_aj.empty:
            df_hist_aj["PRODUTO"] = df_hist_aj["PRODUTO"].apply(txt)
            df_hist_aj["TIPO"] = df_hist_aj["TIPO"].apply(txt)
            df_hist_aj["MOTIVO"] = df_hist_aj["MOTIVO"].apply(txt)
            df_hist_aj["DATA"] = df_hist_aj["DATA"].apply(formatar_data)
            st.table(df_hist_aj)
    else: st.warning(txt("Cadastre produtos primeiro."))

# --- PÁGINA 4: PDV (CAIXA) ---
elif pagina == "🛒 PDV (CAIXA)":
    st.title(f"🛒 {txt('Frente de Caixa')}")
    if 'carrinho' not in st.session_state: st.session_state.carrinho = []

    def callback_adicionar():
        selecao = st.session_state.get("input_busca")
        qtd_in = st.session_state.get("input_qtd", 1)
        if selecao:
            dados = mapa_info[selecao]
            st.session_state.carrinho.append({
                "id": dados['id'], "nome": txt(dados['nome']), "preco_unit": dados['preco_final'],
                "qtd": int(qtd_in), "subtotal_num": dados['preco_final'] * int(qtd_in),
                "estoque_max": dados['estoque_db'], "is_promo": dados['is_promo']
            })
            st.session_state["input_busca"] = None
            st.session_state["input_qtd"] = 1
            st.toast(txt("✅ Adicionado!"))

    col_esq, col_dir = st.columns([0.7, 1.3])
    df_p = carregar_dados("SELECT id, nome, codigo_barras, preco_venda, preco_promocao, data_inicio_promocao, data_fim_promocao, estoque_atual FROM produtos")
    mapa_info = {}
    if not df_p.empty:
        opcoes = []
        for _, r in df_p.iterrows():
            p_f, is_p = calcular_preco_ativo(r['preco_venda'], r['preco_promocao'], r['data_inicio_promocao'], r['data_fim_promocao'])
            label = f"{r['id']} | {txt(r['nome'])} | {r['codigo_barras']} | {formatar_moeda(p_f)} | EST: {int(r['estoque_atual'])}"
            if is_p: label += " 🔥"
            opcoes.append(label)
            mapa_info[label] = {"id": r['id'], "nome": r['nome'], "preco_final": float(p_f), "estoque_db": r['estoque_atual'], "is_promo": is_p}
        
        with col_esq:
            st.subheader(f"🔍 {txt('Seleção')}")
            st.selectbox(txt("Produto"), opcoes, index=None, key="input_busca", placeholder=txt("Pesquisar por nome ou código..."))
            st.number_input(txt("Qtd"), min_value=1, value=1, key="input_qtd")
            st.button(txt("➕ Adicionar ao Carrinho"), on_click=callback_adicionar, use_container_width=True)

    with col_dir:
        resumo = st.container(border=True)
        with resumo:
            val_bruto_venda = sum(item['subtotal_num'] for item in st.session_state.carrinho)
            val_total_venda = 0.0
            st.markdown(f"<div style='background-color:#f0fff4;padding:10px;border-radius:8px;border:2px solid #22c55e;text-align:center;'><span style='font-size:12px;font-weight:bold;color:#166534;'>{txt('Total Líquido')}</span><br><span style='font-size:38px;font-weight:900;color:#166534;'>{formatar_moeda(val_total_venda)}</span></div>", unsafe_allow_html=True)
            
            desc_pct = st.number_input(txt("Desconto % (itens normais)"), min_value=0.0, max_value=100.0, value=0.0, step=0.5)

            desconto_monetario = 0.0
            for item in st.session_state.carrinho:
                if item['is_promo']: val_total_venda += item['subtotal_num']
                else:
                    orig = item['subtotal_num']
                    com_d = orig * (1 - (desc_pct / 100))
                    val_total_venda += com_d
                    desconto_monetario += (orig - com_d)
            
            pagamento = st.selectbox(txt("Pagamento"), [txt("Pix"), txt("Dinheiro"), txt("Crédito"), txt("Débito")])
            if pagamento == txt("Crédito"):
                c_p1, c_j1 = st.columns(2)
                parc = c_p1.number_input(txt("Vezes"), 1, 12)
                jur = c_j1.number_input(txt("Taxa %"), 0.0)
                if jur > 0: val_total_venda *= (1 + (jur/100))
            
            col_b1, col_b2 = st.columns(2)
            if col_b1.button(txt("🗑️ Limpar Carrinho"), use_container_width=True):
                st.session_state.carrinho = []
                st.rerun()

            if col_b2.button(txt("🚀 Finalizar"), type="primary", use_container_width=True):
                if st.session_state.carrinho:
                    executar_sql("INSERT INTO vendas (valor_total_venda, forma_pagamento, desconto_aplicado) VALUES (?, ?, ?)", (val_total_venda, pagamento, desconto_monetario))
                    id_v = carregar_dados("SELECT MAX(id) as id FROM vendas").iloc[0]['id']
                    for item in st.session_state.carrinho:
                        executar_sql("INSERT INTO itens_venda (id_venda, id_produto, quantidade, preco_unitario_momento, subtotal) VALUES (?,?,?,?,?)", (id_v, item['id'], item['qtd'], item['preco_unit'], item['subtotal_num']))
                        executar_sql("UPDATE produtos SET estoque_atual = estoque_atual - ? WHERE id = ?", (item['qtd'], item['id']))
                    st.session_state.carrinho = []; st.balloons(); st.rerun()

        st.write(f"📋 **{txt('Carrinho')}**")
        with st.container(height=300):
            for idx, item in enumerate(st.session_state.carrinho):
                with st.container(border=True):
                    c1, c2, c3 = st.columns([3, 1, 0.5])
                    c1.write(f"**{txt(item['nome'])}**")
                    c2.write(formatar_moeda(item['subtotal_num']))
                    if c3.button("❌", key=f"r_{idx}"):
                        st.session_state.carrinho.pop(idx); st.rerun()

# --- PÁGINA 5: ENTRADA NF ---
elif pagina == "📄 ENTRADA DE NF":
    st.title(f"📄 {txt('Entrada de Mercadorias (NF/Cupom)')}")
    df_l = carregar_dados("SELECT id, nome, codigo_barras, preco_custo, estoque_atual, preco_venda, preco_promocao, data_inicio_promocao, data_fim_promocao FROM produtos")
    
    opcoes = []
    if not df_l.empty:
        for _, r in df_l.iterrows():
            p_f, _ = calcular_preco_ativo(r['preco_venda'], r['preco_promocao'], r['data_inicio_promocao'], r['data_fim_promocao'])
            lbl = f"{r['id']} | {txt(r['nome'])} | {r['codigo_barras']} | {formatar_moeda(p_f)} | EST: {int(r['estoque_atual'])}"
            opcoes.append(lbl)

    if not df_l.empty:
        with st.form("nf", clear_on_submit=True):
            p_sel = st.selectbox(txt("Produto"), opcoes, index=None, placeholder=txt("Digite para pesquisar o produto..."))
            c1, c2 = st.columns(2)
            numero_nf = c1.text_input(txt("Número da NF / Cupom"))
            data_entrada = c2.date_input(txt("Data de Entrada"), value=date.today())
            c3, c4 = st.columns(2)
            qtd_e = c3.number_input(txt("Quantidade"), min_value=1, value=1)
            custo_e = c4.number_input(txt("Custo Unitário na Nota"), min_value=0.0, step=0.01)
            
            if st.form_submit_button(txt("📥 Confirmar Entrada"), use_container_width=True):
                if not p_sel or not numero_nf:
                    st.warning(txt("Selecione o produto e informe o número da nota."))
                else:
                    id_p = int(p_sel.split(" | ")[0])
                    dados_p = df_l[df_l['id'] == id_p].iloc[0]
                    n_est = int(dados_p['estoque_atual']) + qtd_e
                    custo_m = ((int(dados_p['estoque_atual']) * float(dados_p['preco_custo'])) + (qtd_e * custo_e)) / n_est
                    executar_sql("UPDATE produtos SET estoque_atual=?, preco_custo=? WHERE id=?", (n_est, custo_m, id_p))
                    executar_sql("INSERT INTO entradas_nf (id_produto, quantidade, custo_unitario, numero_nf, data_entrada) VALUES (?,?,?,?,?)", (id_p, qtd_e, custo_e, numero_nf, data_entrada))
                    st.success(txt("Entrada confirmada!")); st.rerun()
        
        st.subheader(f"📊 {txt('Histórico Recente de Entradas')}")
        df_h = carregar_dados("""
            SELECT e.numero_nf as NF, p.nome as PRODUTO, e.quantidade as QTD, e.custo_unitario as CUSTO, e.data_entrada as DATA 
            FROM entradas_nf e 
            JOIN produtos p ON e.id_produto = p.id 
            ORDER BY e.data_registro DESC LIMIT 10
        """)
        if not df_h.empty:
            df_h["PRODUTO"] = df_h["PRODUTO"].apply(txt)
            df_h["CUSTO"] = df_h["CUSTO"].apply(formatar_moeda)
            df_h["DATA"] = df_h["DATA"].apply(formatar_data)
            st.dataframe(df_h, use_container_width=True, hide_index=True)

# --- PÁGINA 6: ESTOQUE E PRODUTOS (GESTÃO) ---
elif pagina == "📦 ESTOQUE E PRODUTOS":
    st.title(f"📦 {txt('Gestão de Catálogo')}")
    t1, t2, t3 = st.tabs([txt("📋 Lista Geral"), txt("✏️ Editar Produto"), txt("➕ Novo Cadastro")])
    with t1: 
        df_lista_geral = carregar_dados("SELECT id as ID, codigo_barras as CÓDIGO, nome as NOME, estoque_atual as ESTOQUE, preco_custo as CUSTO, preco_venda as VENDA, preco_promocao as PROMO, data_inicio_promocao as INÍCIO, data_fim_promocao as FIM FROM produtos")
        if not df_lista_geral.empty:
            df_lista_geral["NOME"] = df_lista_geral["NOME"].apply(txt)
            df_lista_geral["CUSTO"] = df_lista_geral["CUSTO"].apply(formatar_moeda)
            df_lista_geral["VENDA"] = df_lista_geral["VENDA"].apply(formatar_moeda)
            df_lista_geral["PROMO"] = df_lista_geral["PROMO"].apply(formatar_moeda)
            df_lista_geral["INÍCIO"] = df_lista_geral["INÍCIO"].apply(formatar_data)
            df_lista_geral["FIM"] = df_lista_geral["FIM"].apply(formatar_data)
            st.dataframe(df_lista_geral, use_container_width=True, hide_index=True)
    with t2:
        df_e = carregar_dados("SELECT id, nome, codigo_barras, preco_venda, preco_promocao, data_inicio_promocao, data_fim_promocao, estoque_atual FROM produtos")
        if not df_e.empty:
            opcoes_edit = [f"{r['id']} | {txt(r['nome'])} ({r['codigo_barras']})" for _, r in df_e.iterrows()]
            sel = st.selectbox(txt("Escolha o produto para editar:"), opcoes_edit, index=None, placeholder=txt("Digite para pesquisar..."))
            
            if sel:
                id_e = sel.split(" | ")[0]; d_a = carregar_dados(f"SELECT * FROM produtos WHERE id={id_e}").iloc[0]
                with st.form("edit"):
                    n_n = st.text_input(txt("Nome"), d_a['nome']).upper()
                    n_m = st.text_input(txt("Marca"), d_a['marca'] if d_a['marca'] else "").upper()
                    n_d = st.text_area(txt("Descrição"), d_a['descricao'] if d_a['descricao'] else "").upper()
                    n_v = st.number_input(txt("Preço de Venda Regular"), value=float(d_a['preco_venda']))
                    
                    st.divider()
                    st.markdown(f"### {txt('Promoção')}")
                    p_v = st.number_input(txt("Preço de Promoção (0 para remover)"), value=float(d_a['preco_promocao']) if d_a['preco_promocao'] and not pd.isna(d_a['preco_promocao']) else 0.0)
                    
                    di_val = datetime.strptime(str(d_a['data_inicio_promocao']), '%Y-%m-%d').date() if d_a['data_inicio_promocao'] and not pd.isna(d_a['data_inicio_promocao']) else date.today()
                    df_val = datetime.strptime(str(d_a['data_fim_promocao']), '%Y-%m-%d').date() if d_a['data_fim_promocao'] and not pd.isna(d_a['data_fim_promocao']) else date.today() + timedelta(days=30)
                    
                    c_d1, c_d2 = st.columns(2)
                    n_di = c_d1.date_input(txt("Início da Promoção"), value=di_val)
                    n_df = c_d2.date_input(txt("Fim da Promoção"), value=df_val)
                    
                    if st.form_submit_button(txt("💾 Salvar Alterações")):
                        executar_sql("""
                            UPDATE produtos 
                            SET nome=?, marca=?, descricao=?, preco_venda=?, preco_promocao=?, data_inicio_promocao=?, data_fim_promocao=? 
                            WHERE id=?
                        """, (n_n, n_m, n_d, n_v, p_v if p_v > 0 else None, n_di if p_v > 0 else None, n_df if p_v > 0 else None, id_e))
                        st.success(txt("Salvo!")); st.rerun()
    with t3:
        with st.form("novo"):
            st.markdown(f"### {txt('Informações Básicas')}")
            c_c = st.text_input(txt("Código de Barras (EAN)"))
            c_n = st.text_input(txt("Nome do Produto")).upper()
            c_m = st.text_input(txt("Marca")).upper()
            c_d = st.text_area(txt("Descrição")).upper()
            c_v = st.number_input(txt("Preço de Venda Regular"), min_value=0.0)
            
            st.divider()
            st.markdown(f"### {txt('Promoção Inicial (Opcional)')}")
            c_p = st.number_input(txt("Preço de Promoção (0 para nenhum)"), min_value=0.0, value=0.0)
            c_dd1, c_dd2 = st.columns(2)
            c_di = c_dd1.date_input(txt("Início da Promoção"), value=date.today())
            c_df = c_dd2.date_input(txt("Fim da Promoção"), value=date.today() + timedelta(days=30))
            
            if st.form_submit_button(txt("✅ Cadastrar")):
                if c_c and c_n:
                    executar_sql("""
                        INSERT INTO produtos (codigo_barras, nome, marca, descricao, preco_venda, preco_promocao, data_inicio_promocao, data_fim_promocao) 
                        VALUES (?,?,?,?,?,?,?,?)
                    """, (c_c, c_n, c_m, c_d, c_v, c_p if c_p > 0 else None, c_di if c_p > 0 else None, c_df if c_p > 0 else None))
                    st.success(txt("Cadastrado com sucesso!")); st.rerun()
                else:
                    st.error(txt("Código e Nome são obrigatórios."))