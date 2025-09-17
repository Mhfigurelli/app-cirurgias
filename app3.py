import streamlit as st
import pandas as pd
import re
import os
import requests
import socket
import time
from difflib import SequenceMatcher
from urllib3.util.retry import Retry
from requests.adapters import HTTPAdapter
import PyPDF2
from io import BytesIO

# ==== TENTATIVAS DE IMPORT OPCIONAIS ====
try:
    import pdfplumber
    HAS_PDFPLUMBER = True
except ImportError:
    HAS_PDFPLUMBER = False

try:
    import fitz  # PyMuPDF
    HAS_FITZ = True
except ImportError:
    HAS_FITZ = False

try:
    import easyocr
    HAS_EASYOCR = True
except ImportError:
    HAS_EASYOCR = False

try:
    import cv2
    import numpy as np
    from PIL import Image
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False

try:
    import pytesseract
    HAS_TESSERACT = True
except ImportError:
    HAS_TESSERACT = False

# ==== ARQUIVOS ====
DATA_FILE = 'cirurgias.csv'
PROCESSED_FILE = 'processed_files.txt'
PLANO_FILE = 'plano_atual.csv'

# ==== IGNORADOS EM SESSÃO ====
if 'codigos_ignorados' not in st.session_state:
    st.session_state.codigos_ignorados = {'10101012'}

# ==== MAPAS TUSS (principais) ====
PROCEDIMENTO_CODIGOS = {
    'BIOPSIA ENDOSCÓPICA DE BEXIGA': '31103030',
    'URETROTOMIA INTERNA': '31104223',
    'CISTOSCOPIA E/OU URETROSCOPIA': '40201066',
    'TUMOR URETRAL - EXCISÃO': '31104185',
    'CIRURGIA ESTERILIZADORA MASCULINA': '31205070',
    'VASECTOMIA': '31205070',
    'COLO VESICAL - RESSECCAO ENDOSCOPICA': '31103219',
    'TUMOR VESICAL - RESSECCAO ENDOSCOPICA': '31103456',
    'CATETERISMO URETERAL UNILATERAL': '31102034',
    'CATETERISMO URETERAL UNILATERAL COM CISTÔMETRO': '31102034',
    'CISTOMETRIA': '31102052',
    'CISTOMETRIA COM CISTÔMETRO': '31102060',
    'CISTOSCOPIA': '40201058',
    'CISTOSCOPIA COM BIÓPSIA': '31103022',
    'CISTOSCOPIA COM CATETERISMO URETERAL': '40201066',
    'CISTOSCOPIA COM DILATAÇÃO URETRAL': '40201074',
    'CISTOSCOPIA COM RETIRADA DE CORPO ESTRANHO': '40201082',
    'CISTOSCOPIA COM RETIRADA DE CÁLCULO': '40201090',
    'CISTOSCOPIA COM RESSECÇÃO DE TUMOR': '40201104',
    'DILATAÇÃO URETRAL': '31104150',
    'NEFRECTOMIA PARCIAL': '31101070',
    'NEFRECTOMIA TOTAL': '31101089',
    'NEFROLITOTOMIA PERCUTÂNEA': '31101100',
    'NEFROPEXIA': '31101119',
    'NEFRORRAFIA': '31101127',
    'NEFROSTOMIA': '31101135',
    'PIELOLITOTOMIA': '31101143',
    'PIELOLITOTOMIA PERCUTÂNEA': '31101151',
    'PIELOLITOTRIPSIA': '31101160',
    'PIELONEFROLITOTOMIA': '31101178',
    'PIELONEFROSTOMIA': '31101186',
    'PIELOTOMIA': '31101194',
    'PROSTATECTOMIA RADICAL': '31204082',
    'PROSTATECTOMIA SUPRAPÚBICA': '31204090',
    'PROSTATECTOMIA TRANSVESICAL': '31204104',
    'RESSECÇÃO TRANSURETRAL DA PRÓSTATA': '31204112',
    'URETERECTOMIA': '31104207',
    'URETEROLISE': '31104215',
    'URETEROLITOTOMIA': '31104231',
    'URETEROLITOTRIPSIA': '31104240',
    'URETERONEFRECTOMIA': '31104258',
    'URETEROPLASTIA': '31104266',
    'URETEROURETEROSTOMIA': '31104274',
    'URETEROVESICOSTOMIA': '31104282',
    'VASO-VASOSTOMIA': '31205088',
    'RETIRADA ENDOSCOPICA DE DUPLO J': '31103472'
}

CODIGOS_TUSS = {
    '31103000': 'BIOPSIA ENDOSCOPICA DE BEXIGA',
    '31103030': 'BIOPSIA ENDOSC. BEXIGA (INCLUI CISTOSCOPIA)',
    '31103375': 'INCONT URINARIA C/COLPO ANT(C/S PROTESE)',
    '31206204': 'BIOPSIA PENIANA',
    '31206034': 'BIOPSIA DE PROSTATA POR AGULHA',
    '31102077': 'COLOCACAO URETEROSCOPICA DE DUPLO J',
    '31102085': 'DILATACAO ENDOSCOPICA UNILATERAL',
    '31102565': 'URETERORRENOLITOTRIPSIA RIGIDA',
    '31102084': 'DILATACAO ENDOSCOPICA',
    '31102855': 'DILATACAO ENDOSCOPICA UNILATERAL',
    '31104223': 'URETROTOMIA INTERNA',
    '31104134': 'MEATOPLASTIA (RETALHO CUTANEO)',
    '31106134': 'MEATOPLASTIA',
    '31201130': 'RESSECCAO ENDOSCOPICA DA PROSTATA',
    '31201012': 'CISTOSCOPIA',
    '31201015': 'CISTOSCOPIA COM BIOPSIA',
    '31201020': 'CISTOSCOPIA COM FULGURAÇÃO',
    '31205070': 'CIRURGIA ESTERILIZADORA MASCULINA',
    '31206162': 'PENIS CURVO CONGENITO',
    '31206182': 'PENIS CURVO CONGENITO - TRATAMENTO CIRURGICO',
    '31206212': 'PLASTICA DO FREIO BALANO-PREPUCIAL',
    '31206220': 'POSTECTOMIA',
    '31206520': 'POSTECTOMIA',
    '31205023': 'VASECTOMIA',
    '31205071': 'VASECTOMIA',
    '31103219': 'COLO VESICAL - RESSECCAO ENDOSCOPICA',
    '31103456': 'TUMOR VESICAL - RESSECCAO ENDOSCOPICA',
    '31103472': 'RETIRADA ENDOSCOPICA DE DUPLO J',
    '31103378': 'INCONT URINARIA C/COLPO POST(C/S PROTESE)',
    '31103380': 'INCONT URINARIA C/SLING RETROPUBICO',
    '31103382': 'INCONT URINARIA C/SLING TRANSOBTURADOR',
    '31306039': 'CORRECAO DE ROTURA PERINEAL III GRAU',
    '31306040': 'CORRECAO DE ROTURA PERINEAL IV GRAU',
    '31306038': 'CORRECAO DE ROTURA PERINEAL II GRAU',
    '31307027': 'CIRURGIA PROLAPSO VIA ALTA/BAIXA',
    '31307028': 'COLPOPERINEOPLASTIA ANTERIOR',
    '31307029': 'COLPOPERINEOPLASTIA POSTERIOR',
    '31307030': 'COLPOPERINEOPLASTIA ANT+POST',
    '31307031': 'HISTERECTOMIA VAGINAL P/ PROLAPSO UTERINO',
    '31201067': 'HISTEROSCOPIA DIAGNOSTICA',
    '31201068': 'HISTEROSCOPIA CIRURGICA',
    '31201069': 'RESSECCAO ENDOSCOPICA DE MIOMA',
    '31201070': 'RESSECCAO ENDOSCOPICA DE SEPTO UTERINO',
    '30701010': 'ANESTESIA GERAL',
    '30701015': 'ANESTESIA REGIONAL',
    '30701020': 'ANESTESIA LOCAL',
    '30701025': 'SEDACAO CONSCIENTE',
}

# ==== LOG MANAGER ====
class LogManager:
    def __init__(self):
        if 'logs' not in st.session_state:
            st.session_state.logs = []
    def add_log(self, message, log_type="INFO"):
        timestamp = pd.Timestamp.now().strftime("%H:%M:%S")
        log_entry = f"[{timestamp}] {log_type}: {message}"
        st.session_state.logs.append(log_entry)
    def get_logs(self):
        return st.session_state.get('logs', [])
    def clear_logs(self):
        st.session_state['logs'] = []

log_manager = LogManager()

# ==== UTIL NOME ====
def normalizar_nome(nome: str) -> str:
    if not nome:
        return ""
    import unicodedata
    nome = unicodedata.normalize('NFKD', nome)
    nome = ''.join([c for c in nome if not unicodedata.combining(c)])
    nome = re.sub(r'[^a-zA-Z0-9\s]', '', nome)
    nome = ' '.join(nome.split()).lower()
    return nome

def comparar_nomes(nome1, nome2, threshold=0.6):
    if not nome1 or not nome2:
        return False
    n1 = normalizar_nome(nome1)
    n2 = normalizar_nome(nome2)
    if n1 == n2:
        return True
    ratio = SequenceMatcher(None, n1, n2).ratio()
    if ratio >= threshold:
        return True
    p1 = set(n1.split())
    p2 = set(n2.split())
    if len(p1.intersection(p2)) >= 2:
        return True
    for a in p1:
        for b in p2:
            if len(a) > 3 and len(b) > 3 and (a in b or b in a):
                if (p1 - {a}).intersection(p2 - {b}):
                    return True
    return False

# ==== PDF/TEXTO ====
def extrair_texto_pdf_simples(arquivo):
    try:
        arquivo.seek(0)
        reader = PyPDF2.PdfReader(arquivo)
        texto = ""
        for pagina in reader.pages:
            t = pagina.extract_text() or ""
            texto += t + "\n"
        return texto
    except Exception as e:
        log_manager.add_log(f"Erro ao ler PDF com PyPDF2: {e}", "ERROR")
        return ""

def extrair_texto_pdf_com_ocr(pdf_file, pdf_name):
    text = ""
    pdf_file.seek(0)
    text = extrair_texto_pdf_simples(pdf_file)
    if text and len(text.strip()) > 100:
        log_manager.add_log(f"Texto extraído diretamente de {pdf_name}")
        return text
    if HAS_FITZ and HAS_CV2:
        try:
            pdf_file.seek(0)
            content = pdf_file.read()
            doc = fitz.open(stream=content, filetype="pdf")
            log_manager.add_log(f"Tentando OCR em {len(doc)} páginas de {pdf_name}")
            for page_num, page in enumerate(doc, start=1):
                page_text = page.get_text() or ""
                if page_text.strip():
                    text += page_text + "\n"
                else:
                    pix = page.get_pixmap()
                    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                    if HAS_TESSERACT:
                        try:
                            page_text = pytesseract.image_to_string(img)
                            text += (page_text or "") + "\n"
                            log_manager.add_log(f"Página {page_num}: OCR realizado")
                        except Exception:
                            log_manager.add_log(f"Página {page_num}: Falha no OCR", "WARNING")
            doc.close()
        except Exception as e:
            log_manager.add_log(f"Erro no OCR: {e}", "ERROR")
    else:
        log_manager.add_log("OCR não disponível - instale fitz e cv2", "WARNING")
    return text

# ==== API KEY (segura) ====
def get_deepseek_key():
    key = os.getenv("DEEPSEEK_API_KEY")
    if key:
        return key
    # tenta secrets, sem quebrar quando não existir
    try:
        _ = st.secrets
        key = st.secrets.get("DEEPSEEK_API_KEY", "")
        if key:
            return key
    except Exception:
        pass
    # fallback: session_state (sidebar)
    return st.session_state.get("DEEPSEEK_API_KEY", "")

# ==== IA DEEPSEEK ====
def corrigir_texto_com_deepseek(text, api_key):
    """Usa API DeepSeek para processar texto de cirurgias"""
    if not api_key:
        log_manager.add_log("API Key do DeepSeek não configurada — pulando processamento por IA.", "WARNING")
        return text

    session = requests.Session()
    retry_strategy = Retry(total=3, backoff_factor=1, status_forcelist=[500, 502, 503, 504])
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("https://", adapter)

    try:
        socket.create_connection(("api.deepseek.com", 443), timeout=5)
        log_manager.add_log("Conectividade com API DeepSeek verificada")
    except socket.gaierror as e:
        log_manager.add_log(f"Erro de resolução de nome: {e}", "ERROR")
        return text
    except socket.timeout:
        log_manager.add_log("Timeout ao conectar com API DeepSeek", "ERROR")
        return text
    
    start_time = time.time()
    try:
        url = "https://api.deepseek.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        data = {
            "model": "deepseek-chat",
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Você é um assistente que corrige erros de OCR em textos extraídos de PDFs de cirurgias médicas. "
                        "Corrija ortografia, códigos e formatação, mantendo o conteúdo. "
                        "Retorne APENAS no formato 'Nome paciente, Codigo procedimento, data' por linha, sem explicações."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        "Extraia do texto o Nome do Paciente, Código do procedimento de 8 dígitos (pode haver mais de um) e data. "
                        "Se não entender o Código, veja o nome do procedimento e puxe o código TUSS. "
                        "Se a data do procedimento não estiver explícita, use a melhor data inferida. "
                        "Responda apenas no formato 'Nome, Codigo, data':\n\n" + text
                    ),
                },
            ],
            "temperature": 0.3,
        }
        response = session.post(url, headers=headers, json=data, timeout=120)
        response.raise_for_status()
        response_json = response.json()
        end_time = time.time()
        log_manager.add_log(f"Tempo de resposta da API DeepSeek: {end_time - start_time:.2f} segundos")
        return response_json['choices'][0]['message']['content']
    except requests.exceptions.RequestException as e:
        log_manager.add_log(f"Erro ao chamar a API do DeepSeek: {e}", "ERROR")
        return text

# ==== PLANO (LOCAL) ====
def processar_extrato_plano_local(texto):
    dados = []
    linhas = texto.split('\n')
    nome_atual = ""
    palavras_plano = [
        'NACIONAL','ESTADUAL','SEMIPRIVATIVO','UNIPART','GLOBAL','UNIMAX','PME','PRIVATIVO',
        'SEGUROS','EMPRESARIAL','FAMILIAR','INDIVIDUAL','COLETIVO','ADESAO','FAIXAS','EMP','GLOB',
        'CPARTIC','CPPART','MERCOSUL','PARC'
    ]
    log_manager.add_log(f"Processando {len(linhas)} linhas do extrato do plano (local)")

    for i, linha in enumerate(linhas):
        linha = linha.strip()

        # Nome do paciente
        if any(p in linha for p in palavras_plano):
            partes = linha.split()
            nome_partes = []
            for parte in partes:
                if re.match(r'^\d', parte) or parte in palavras_plano:
                    break
                nome_partes.append(parte)
            nome_atual = ' '.join(nome_partes)
            # linha anterior pode completar o nome
            if i > 0:
                anterior = linhas[i-1].strip()
                if (anterior.isupper() and len(anterior) < 30 and
                    not re.match(r'^\d', anterior) and
                    'CONSULTA' not in anterior and 'R$' not in anterior):
                    nome_atual = anterior + " " + nome_atual

        # Procedimento
        elif re.match(r'^\d{2}/\d{2}', linha) and nome_atual:
            linha_completa = linha
            j = i + 1
            while j < len(linhas) and not re.search(r'\d+,\d{2}.*R\$', linha_completa):
                proxima = linhas[j].strip()
                if re.match(r'^\d{2}/\d{2}', proxima) or any(p in proxima for p in palavras_plano) or not proxima:
                    break
                linha_completa += " " + proxima
                j += 1
                if j - i > 5:
                    break

            codigo_encontrado = None
            for codigo in CODIGOS_TUSS:
                if codigo in linha_completa:
                    codigo_encontrado = codigo
                    break
            if not codigo_encontrado:
                m = re.search(r'\b(\d{8})\b', linha_completa)
                if m:
                    codigo_encontrado = m.group(1)

            if codigo_encontrado and codigo_encontrado not in st.session_state.codigos_ignorados:
                partes = linha_completa.split()
                data = partes[0] if partes else ""
                valores_decimais = re.findall(r'(\d+,\d{2})', linha_completa)
                valor = valores_decimais[0] if valores_decimais else "0,00"
                log_manager.add_log(f"Procedimento (plano): {nome_atual} - {codigo_encontrado} - {data} - R$ {valor}")
                dados.append({
                    'Nome do paciente': nome_atual,
                    'Número do procedimento': codigo_encontrado,
                    'Data': data,
                    'Valor': valor
                })

    log_manager.add_log(f"Total de procedimentos extraídos do plano: {len(dados)}")
    return dados

def extrair_dados_plano(pdf_file):
    log_manager.add_log("Iniciando extração do plano (local)")
    texto = extrair_texto_pdf_simples(pdf_file)
    if not texto or len(texto.strip()) < 100:
        log_manager.add_log("Tentando extração com OCR", "WARNING")
        pdf_file.seek(0)
        texto = extrair_texto_pdf_com_ocr(pdf_file, "plano")
    log_manager.add_log(f"Texto extraído do plano: {len(texto)} chars")
    dados = processar_extrato_plano_local(texto)
    df_plano = pd.DataFrame(dados)
    if df_plano.empty:
        df_plano = pd.DataFrame(columns=['Nome do paciente', 'Número do procedimento', 'Data', 'Valor'])
    log_manager.add_log(f"Extração do plano finalizada: {len(df_plano)} registros")
    return df_plano

# ==== CIRURGIAS (IA + fallback) ====
def extrair_dados_cirurgia(pdf_file, pdf_name, api_key):
    dados = []
    seen_per_pdf = set()

    if os.path.exists(PROCESSED_FILE):
        with open(PROCESSED_FILE, 'r') as f:
            processed_files = {line.strip() for line in f if line.strip()}
        if pdf_name in processed_files:
            log_manager.add_log(f"Arquivo {pdf_name} já foi processado", "WARNING")
            return pd.DataFrame(dados)

    text = extrair_texto_pdf_com_ocr(pdf_file, pdf_name)
    log_manager.add_log(f"Texto extraído de {pdf_name}: {len(text)} chars")

    corrected_text = corrigir_texto_com_deepseek(text, api_key)
    log_manager.add_log(f"Texto corrigido pela API para {pdf_name}")

    if corrected_text:
        linhas = corrected_text.strip().split('\n')
        log_manager.add_log(f"Processando {len(linhas)} linhas do texto corrigido")
        for linha in linhas:
            if not linha.strip():
                continue
            colunas = [c.strip() for c in linha.split(',')]
            if len(colunas) == 3:
                nome, codigo, data = colunas
                if codigo in st.session_state.codigos_ignorados:
                    log_manager.add_log(f"Código {codigo} ignorado (consulta) - {nome}")
                    continue
                if re.match(r'^\d{8}$', codigo) and codigo not in seen_per_pdf:
                    log_manager.add_log(f"Procedimento válido: {nome}, {codigo}, {data}")
                    dados.append({
                        'Código': codigo,
                        'Paciente': nome,
                        'Data': data,
                        'Valor Esperado': "0,00",
                        'Urgência': 'NÃO',
                        'Pago': 'PENDENTE',
                        'Valor Pago': '0,00'
                    })
                    seen_per_pdf.add(codigo)
                else:
                    log_manager.add_log(f"Rejeitado: código {codigo} inválido/duplicado")

    # fallback por nome do procedimento
    if not dados:
        log_manager.add_log("Fallback: mapeamento manual de procedimentos")
        for proc_nome, proc_codigo in PROCEDIMENTO_CODIGOS.items():
            if proc_codigo in st.session_state.codigos_ignorados:
                continue
            if re.search(re.escape(proc_nome), text, re.IGNORECASE) and proc_codigo not in seen_per_pdf:
                log_manager.add_log(f"Procedimento (fallback): {proc_nome} -> {proc_codigo}")
                dados.append({
                    'Código': proc_codigo,
                    'Paciente': pdf_name.split('.')[0],
                    'Data': "Desconhecida",
                    'Valor Esperado': "0,00",
                    'Urgência': 'NÃO',
                    'Pago': 'PENDENTE',
                    'Valor Pago': '0,00'
                })
                seen_per_pdf.add(proc_codigo)

    if dados:
        with open(PROCESSED_FILE, 'a') as f:
            f.write(pdf_name + '\n')
        log_manager.add_log(f"{pdf_name} marcado como processado")

    log_manager.add_log(f"Extração finalizada para {pdf_name}: {len(dados)} procedimentos")
    return pd.DataFrame(dados)

# ==== COMPARAÇÃO PAGAMENTO ====
def atualizar_status_pagamento(df_cirurgias, df_plano):
    if df_plano.empty:
        log_manager.add_log("Dados do plano vazios", "WARNING")
        return df_cirurgias

    log_manager.add_log("=== INICIANDO COMPARAÇÃO DE PAGAMENTOS ===")
    for col, default in [('Pago','PENDENTE'),('Valor Pago','0,00')]:
        if col not in df_cirurgias.columns:
            df_cirurgias[col] = default

    df_cirurgias['Pago'] = 'NÃO PAGO'
    df_cirurgias['Valor Pago'] = '0,00'

    for index, row_c in df_cirurgias.iterrows():
        paciente_c = str(row_c['Paciente']).strip()
        codigo_c = str(row_c['Código']).strip()
        encontrou = False

        for _, row_p in df_plano.iterrows():
            paciente_p = str(row_p['Nome do paciente']).strip()
            codigo_p = str(row_p['Número do procedimento']).strip()
            valor_p = str(row_p['Valor']).strip()

            if (codigo_c == codigo_p) and comparar_nomes(paciente_c, paciente_p):
                log_manager.add_log(f"✅ PAGO: {paciente_c} - {codigo_c} - Valor: {valor_p}")
                df_cirurgias.at[index, 'Pago'] = 'PAGO'
                df_cirurgias.at[index, 'Valor Pago'] = valor_p
                encontrou = True
                break

        if not encontrou:
            log_manager.add_log(f"❌ Não pago: {paciente_c} - {codigo_c}")

    log_manager.add_log("=== COMPARAÇÃO FINALIZADA ===")
    return df_cirurgias

# ==== CARGA INICIAL ====
if os.path.exists(DATA_FILE):
    df_cirurgias = pd.read_csv(DATA_FILE)
    if 'Código' in df_cirurgias.columns:
        df_cirurgias['Código'] = df_cirurgias['Código'].astype(str)
    for col, default in [('Pago','PENDENTE'),('Urgência','NÃO'),('Valor Pago','0,00')]:
        if col not in df_cirurgias.columns:
            df_cirurgias[col] = default
else:
    df_cirurgias = pd.DataFrame(columns=['Código','Paciente','Data','Valor Esperado','Urgência','Pago','Valor Pago'])

df_plano_atual = pd.DataFrame()
if os.path.exists(PLANO_FILE):
    df_plano_atual = pd.read_csv(PLANO_FILE)

# ==== UI ====
st.title("🏥 Comparador de Cirurgias e Pagamentos")
st.caption("Versão Híbrida: IA (DeepSeek) para cirurgias | processamento local para plano")

# Sidebar config (API key)
with st.sidebar:
    st.subheader("🔑 Configuração")
    st.info("Informe a DEEPSEEK_API_KEY (ou defina via variável de ambiente / secrets.toml).")
    st.session_state["DEEPSEEK_API_KEY"] = st.text_input(
        "DEEPSEEK_API_KEY",
        value=st.session_state.get("DEEPSEEK_API_KEY",""),
        type="password",
        help="Usada apenas localmente nesta sessão."
    )
    st.markdown("---")
    st.caption("Dica: defina `DEEPSEEK_API_KEY` no ambiente ou em `.streamlit/secrets.toml`.")

DEEPSEEK_API_KEY = get_deepseek_key()

tab1, tab2, tab3, tab4 = st.tabs(["📥 Adicionar Dados", "📊 Dados Processados", "🔧 Ferramentas", "📋 Logs"])

# === TAB 1: ADICIONAR ===
with tab1:
    st.header("📥 Adicionar Dados ao Sistema")

    # Manual
    st.subheader("➕ Adicionar Cirurgia Manualmente")
    with st.container():
        col1, col2 = st.columns(2)
        with col1:
            paciente_manual = st.text_input("Nome do Paciente:")
            codigo_manual = st.text_input("Código do Procedimento (8 dígitos):")
        with col2:
            data_manual = st.date_input("Data do Procedimento:")
            urgencia_manual = st.selectbox("É urgência?", ["NÃO","SIM"])

        if st.button("✅ Adicionar Cirurgia", type="primary"):
            if paciente_manual and codigo_manual and data_manual:
                if re.match(r'^\d{8}$', codigo_manual):
                    data_str = data_manual.strftime("%d/%m/%Y")
                    # salvar
                    if os.path.exists(DATA_FILE):
                        df_temp = pd.read_csv(DATA_FILE)
                        if 'Código' in df_temp.columns:
                            df_temp['Código'] = df_temp['Código'].astype(str)
                    else:
                        df_temp = pd.DataFrame(columns=['Código','Paciente','Data','Valor Esperado','Urgência','Pago','Valor Pago'])

                    duplicata = df_temp[
                        (df_temp['Código']==codigo_manual) &
                        (df_temp['Paciente']==paciente_manual) &
                        (df_temp['Data']==data_str)
                    ]
                    if not duplicata.empty:
                        st.error("❌ Cirurgia já existe!")
                    else:
                        nova = pd.DataFrame({
                            'Código':[codigo_manual],
                            'Paciente':[paciente_manual],
                            'Data':[data_str],
                            'Valor Esperado':['0,00'],
                            'Urgência':[urgencia_manual],
                            'Pago':['PENDENTE'],
                            'Valor Pago':['0,00']
                        })
                        df_temp = pd.concat([df_temp, nova], ignore_index=True)
                        for col, default in [('Urgência','NÃO'),('Valor Pago','0,00'),('Pago','PENDENTE')]:
                            if col not in df_temp.columns:
                                df_temp[col] = default
                        df_temp.to_csv(DATA_FILE, index=False)
                        st.success(f"✅ Cirurgia adicionada: {paciente_manual} - {codigo_manual}")
                        # comparar se existir plano
                        if not df_plano_atual.empty:
                            df_proc = atualizar_status_pagamento(df_temp, df_plano_atual)
                            df_proc.to_csv(DATA_FILE, index=False)
                        st.rerun()
                else:
                    st.error("❌ Código deve ter 8 dígitos!")
            else:
                st.error("❌ Preencha todos os campos!")

    st.divider()

    # Upload cirurgias (PDF)
    st.subheader("📄 Upload PDFs de Cirurgias")
    st.caption("🤖 Usa API DeepSeek para melhor extração")
    if os.path.exists(PROCESSED_FILE):
        with open(PROCESSED_FILE,'r') as f:
            pr = [line.strip() for line in f if line.strip()]
        if pr:
            st.info(f"📁 Já processados: {', '.join(pr[-3:])}")

    uploaded_cirurgias = st.file_uploader(
        "Selecione PDFs das cirurgias",
        type="pdf",
        accept_multiple_files=True,
        help="PDFs são marcados como NÃO urgência"
    )
    if uploaded_cirurgias:
        with st.spinner(f"Processando {len(uploaded_cirurgias)} arquivo(s) com IA..."):
            temp_df = pd.DataFrame(columns=['Código','Paciente','Data','Valor Esperado','Urgência','Pago','Valor Pago'])
            for pdf in uploaded_cirurgias:
                new_df = extrair_dados_cirurgia(pdf, pdf.name, DEEPSEEK_API_KEY)
                if not new_df.empty:
                    temp_df = pd.concat([temp_df, new_df], ignore_index=True)

            if not temp_df.empty:
                if os.path.exists(DATA_FILE):
                    df_cir = pd.read_csv(DATA_FILE)
                    if 'Código' in df_cir.columns:
                        df_cir['Código'] = df_cir['Código'].astype(str)
                else:
                    df_cir = pd.DataFrame(columns=['Código','Paciente','Data','Valor Esperado','Urgência','Pago','Valor Pago'])

                df_cir = pd.concat([df_cir, temp_df]).drop_duplicates(
                    subset=['Código','Paciente','Data'], keep='last'
                ).reset_index(drop=True)

                if not df_plano_atual.empty:
                    df_cir = atualizar_status_pagamento(df_cir, df_plano_atual)

                df_cir.to_csv(DATA_FILE, index=False)
                st.success(f"✅ {len(temp_df)} cirurgias adicionadas!")
                st.rerun()
            else:
                st.warning("⚠️ Nenhum dado encontrado nos PDFs")

    st.divider()

    # Upload plano (PDF)
    st.subheader("💰 Upload PDF do Plano de Saúde")
    st.caption("⚡ Processamento local rápido")
    if not df_plano_atual.empty:
        st.info(f"📋 Plano carregado: {len(df_plano_atual)} registros")

    uploaded_plano = st.file_uploader(
        "Selecione o PDF do plano",
        type="pdf",
        help="Extrai nomes, códigos, datas e valores"
    )
    if uploaded_plano:
        with st.spinner("Processando plano localmente..."):
            df_plano = extrair_dados_plano(uploaded_plano)
            if not df_plano.empty:
                df_plano.to_csv(PLANO_FILE, index=False)
                df_plano_atual = df_plano.copy()
                st.success(f"✅ Plano: {len(df_plano)} registros!")
                with st.expander("📋 Preview dos dados"):
                    st.dataframe(df_plano.head(10), use_container_width=True)
                # Atualiza cirurgias
                if os.path.exists(DATA_FILE):
                    df_cx = pd.read_csv(DATA_FILE)
                    if not df_cx.empty:
                        with st.spinner("Atualizando pagamentos..."):
                            df_cx = atualizar_status_pagamento(df_cx, df_plano)
                            df_cx.to_csv(DATA_FILE, index=False)
                        st.success("✅ Pagamentos atualizados!")
                        st.rerun()
            else:
                st.error("❌ Nenhum dado extraído do plano")

# === TAB 2: DADOS ===
with tab2:
    st.header("📊 Dados Processados")

    if os.path.exists(DATA_FILE):
        df_cirurgias = pd.read_csv(DATA_FILE)
        if 'Código' in df_cirurgias.columns:
            df_cirurgias['Código'] = df_cirurgias['Código'].astype(str)

    if not df_cirurgias.empty:
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Total", len(df_cirurgias))
        with col2:
            pagos = (df_cirurgias['Pago'] == 'PAGO').sum()
            perc = (pagos/len(df_cirurgias)*100) if len(df_cirurgias) else 0
            st.metric("Pagos", pagos, delta=f"{perc:.1f}%")
        with col3:
            nao_pagos = (df_cirurgias['Pago'] == 'NÃO PAGO').sum()
            st.metric("Não Pagos", nao_pagos)
        with col4:
            urgencias = (df_cirurgias['Urgência'] == 'SIM').sum()
            st.metric("Urgências", urgencias)

        st.subheader("🏥 Todas as Cirurgias")
        st.dataframe(df_cirurgias, use_container_width=True)

        if not df_plano_atual.empty:
            if st.button("🔄 Reprocessar Comparação"):
                with st.spinner("Reprocessando..."):
                    df_cirurgias = atualizar_status_pagamento(df_cirurgias, df_plano_atual)
                    df_cirurgias.to_csv(DATA_FILE, index=False)
                st.success("✅ Reprocessado!")
                st.rerun()

        st.divider()
        st.subheader("📈 Estatísticas")
        c1, c2 = st.columns(2)
        with c1:
            st.write("**Por Status:**")
            status_counts = df_cirurgias['Pago'].value_counts()
            for status, count in status_counts.items():
                emoji = "✅" if status == "PAGO" else "❌"
                st.write(f"{emoji} {status}: {count}")
        with c2:
            if urgencias > 0:
                urg_pagas = len(df_cirurgias[(df_cirurgias['Urgência'] == 'SIM') & (df_cirurgias['Pago'] == 'PAGO')])
                st.write("**Urgências:**")
                st.write(f"🚨 Total: {urgencias}")
                st.write(f"✅ Pagas: {urg_pagas}")

        st.divider()
        st.subheader("📥 Downloads")
        c1, c2 = st.columns(2)
        with c1:
            csv = df_cirurgias.to_csv(index=False)
            st.download_button(
                "📄 Baixar Cirurgias CSV",
                data=csv,
                file_name=f'cirurgias_{pd.Timestamp.now().strftime("%Y%m%d")}.csv',
                mime='text/csv'
            )
        with c2:
            if not df_plano_atual.empty:
                csv_plano = df_plano_atual.to_csv(index=False)
                st.download_button(
                    "📄 Baixar Plano CSV",
                    data=csv_plano,
                    file_name=f'plano_{pd.Timestamp.now().strftime("%Y%m%d")}.csv',
                    mime='text/csv'
                )
    else:
        st.info("📭 Nenhuma cirurgia cadastrada")

    if not df_plano_atual.empty:
        st.divider()
        st.subheader("💰 Plano Atual")
        st.dataframe(df_plano_atual, use_container_width=True)

# === TAB 3: FERRAMENTAS ===
with tab3:
    st.header("🔧 Ferramentas")

    st.subheader("🚫 Códigos Ignorados")
    for codigo in sorted(st.session_state.codigos_ignorados):
        st.code(codigo)

    c1, c2 = st.columns(2)
    with c1:
        novo_codigo = st.text_input("Adicionar código (8 dígitos):")
    with c2:
        st.write("")
        st.write("")
        if st.button("➕ Adicionar"):
            if novo_codigo and re.match(r'^\d{8}$', novo_codigo):
                st.session_state.codigos_ignorados.add(novo_codigo)
                st.success(f"✅ {novo_codigo} adicionado à lista de ignorados")
                log_manager.add_log(f"Código {novo_codigo} ignorado")
            else:
                st.error("❌ Informe exatamente 8 dígitos.")

    st.divider()

    if not df_cirurgias.empty:
        st.subheader("🗑️ Remover Cirurgias")
        if os.path.exists(DATA_FILE):
            df_c = pd.read_csv(DATA_FILE)
            if 'Código' in df_c.columns:
                df_c['Código'] = df_c['Código'].astype(str)
        else:
            df_c = df_cirurgias.copy()

        indices = st.multiselect(
            "Selecione:",
            df_c.index.tolist(),
            format_func=lambda x: f"{x}: {df_c.iloc[x]['Paciente']} - {df_c.iloc[x]['Código']}"
        )
        if st.button("🗑️ Remover"):
            if indices:
                df_c = df_c.drop(indices).reset_index(drop=True)
                df_c.to_csv(DATA_FILE, index=False)
                st.success(f"✅ {len(indices)} removidas!")
                st.rerun()

    st.divider()

    st.subheader("🔍 Teste de Nomes")
    t1, t2 = st.columns(2)
    with t1:
        nome1 = st.text_input("Nome 1:")
    with t2:
        nome2 = st.text_input("Nome 2:")
    if nome1 and nome2:
        resultado = comparar_nomes(nome1, nome2)
        ratio = SequenceMatcher(None, normalizar_nome(nome1), normalizar_nome(nome2)).ratio()
        if resultado:
            st.success(f"✅ Compatíveis ({ratio:.2f})")
        else:
            st.error(f"❌ Não compatíveis ({ratio:.2f})")

    st.divider()
    st.subheader("🔄 Resetar")
    st.warning("⚠️ Ações irreversíveis!")
    r1, r2, r3 = st.columns(3)
    with r1:
        if st.button("Resetar Cirurgias"):
            df_v = pd.DataFrame(columns=['Código','Paciente','Data','Valor Esperado','Urgência','Pago','Valor Pago'])
            df_v.to_csv(DATA_FILE, index=False)
            if os.path.exists(PROCESSED_FILE):
                os.remove(PROCESSED_FILE)
            st.success("✅ Resetado!")
            st.rerun()
    with r2:
        if st.button("Resetar Plano"):
            if os.path.exists(PLANO_FILE):
                os.remove(PLANO_FILE)
            st.success("✅ Resetado!")
            st.rerun()
    with r3:
        if st.button("Resetar Tudo"):
            df_v = pd.DataFrame(columns=['Código','Paciente','Data','Valor Esperado','Urgência','Pago','Valor Pago'])
            df_v.to_csv(DATA_FILE, index=False)
            for arq in [PLANO_FILE, PROCESSED_FILE]:
                if os.path.exists(arq):
                    os.remove(arq)
            log_manager.clear_logs()
            st.success("✅ Tudo resetado!")
            st.rerun()

# === TAB 4: LOGS ===
with tab4:
    st.header("📋 Logs do Sistema")
    c1, c2 = st.columns([4,1])
    with c2:
        if st.button("🗑️ Limpar"):
            log_manager.clear_logs()
            st.rerun()
    logs = log_manager.get_logs()
    if logs:
        total = len(logs)
        errors = len([l for l in logs if "ERROR" in l])
        warnings = len([l for l in logs if "WARNING" in l])
        m1, m2, m3 = st.columns(3)
        with m1: st.metric("Total", total)
        with m2: st.metric("Avisos", warnings)
        with m3: st.metric("Erros", errors)
        st.divider()
        for log in reversed(logs[-30:]):
            if "ERROR" in log:
                st.error(log)
            elif "WARNING" in log:
                st.warning(log)
            elif "✅" in log:
                st.success(log)
            else:
                st.info(log)
    else:
        st.info("📝 Nenhum log disponível")

# RODAPÉ
st.divider()
st.markdown(
    """<div style='text-align: center'>
    <small><strong>Sistema v4.1</strong> | 🤖 IA para cirurgias | ⚡ Local para plano</small>
    </div>""",
    unsafe_allow_html=True
)
