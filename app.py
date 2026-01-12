# app.py
# Assistant RAG avec authentification, historique persistant par utilisateur

import streamlit as st
from rag_chain import ask
import time
from pathlib import Path
from datetime import datetime
import json
import copy
import markdown
import re
import bcrypt
from io import BytesIO
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
# --- Gestion des utilisateurs ---
def load_users():
    try:
        with open("users.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}

def save_users(users):
    with open("users.json", "w", encoding="utf-8") as f:
        json.dump(users, f, indent=2, ensure_ascii=False)

AUTHORIZED_USERS = load_users()


# --- Persistance des conversations ---
Path("conversations").mkdir(exist_ok=True)

def save_user_conversations(username, data):
    with open(f"conversations/{username}.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def load_user_conversations(username):
    try:
        with open(f"conversations/{username}.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {
            "conversation_history": [],
            "question_count": 0,
            "conversations": [],
            "current_chat": False
        }
def extract_sources(resp):
    """Retourne une liste [(nom_fichier, page)] à partir d'un dict RAG."""
    sources = []
    if not isinstance(resp, dict):
        return sources
    candidates = resp.get('sources') or resp.get('source_documents') or resp.get('documents') or []
    for s in candidates:
        name, page = None, None
        if isinstance(s, dict):
            md = s.get('metadata', {})
            name = s.get('source') or s.get('file') or md.get('source') or md.get('file') or md.get('path')
            page = s.get('page') or md.get('page')
        else:
            name = str(s)
        if name:
            sources.append((name, page))
    return sources
def format_response_text(text, resp=None):
    """Formate le texte de la réponse pour un meilleur affichage et ajoute les sources si présentes."""
    if not text:
        return "Aucune réponse disponible."
    
    # ... ton code de formatage existant ...
    # Nettoyer le texte
    text = str(text).strip()
    text = re.sub(r'\s+', ' ', text)
    lines = text.split('\n')
    formatted_lines = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if line.endswith(':') and len(line) > 3:
            formatted_lines.append(f"\n**{line}**\n")
        elif line.startswith(('-', '•', '*')):
            formatted_lines.append(f"\n{line}")
        elif re.match(r'^\d+\.', line):
            formatted_lines.append(f"\n{line}")
        else:
            formatted_lines.append(line)
    formatted_text = '\n'.join(formatted_lines)
    formatted_text = re.sub(r'\n\n+', '\n\n', formatted_text)
    formatted_text = re.sub(r'\b(important|essentiel|crucial|attention|remarque|note)\b', 
                           r'**\1**', formatted_text, flags=re.IGNORECASE)
    
    # Ajout des sources si présentes
    if resp is not None:
        sources = extract_sources(resp)
        if sources:
            sources_md = "\n\n**Sources utilisées :**\n"
            for name, page in sources:
                if page:
                    sources_md += f"- `{name}` (page {page})\n"
                else:
                    sources_md += f"- `{name}`\n"
            formatted_text += sources_md

    return formatted_text.strip()

def display_formatted_message(content, is_user=False):
    """Affiche un message formaté"""
    if is_user:
        st.markdown(f"""
        <div class="user-message">
            <div class="message-header">
                <span class="avatar">👤</span>
                <span class="label">Vous</span>
            </div>
            <div class="message-content">
                {content}
            </div>
        </div>
        """, unsafe_allow_html=True)
    else:
        # Formater le contenu pour l'assistant
        formatted_content = format_response_text(content)
        st.markdown(f"""
        <div class="assistant-message">
            <div class="message-header">
                <span class="avatar">🤖</span>
                <span class="label">Assistant</span>
            </div>
            <div class="message-content">
                {formatted_content}
            </div>
        </div>
        """, unsafe_allow_html=True)

# --- Initialiser session ---
if 'authenticated' not in st.session_state:
    st.session_state.authenticated = False
if 'username' not in st.session_state:
    st.session_state.username = None
if 'all_conversations' not in st.session_state:
    st.session_state.all_conversations = {}

# --- Interface de connexion ---
if not st.session_state.authenticated:
    st.set_page_config(page_title="Connexion - RAG", layout="centered")
    st.markdown("""
    <style>
        .login-container {
            max-width: 400px;
            margin: 2rem auto;
            padding: 2rem;
            border-radius: 15px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            box-shadow: 0 10px 25px rgba(0,0,0,0.1);
        }
        .login-title {
            color: white;
            text-align: center;
            margin-bottom: 2rem;
            font-size: 2rem;
            font-weight: 600;
        }
        .login-form {
            background: white;
            padding: 2rem;
            border-radius: 10px;
        }
    </style>
    """, unsafe_allow_html=True)
    
    st.markdown("""
    <div class="login-container">
        <h1 class="login-title">🔐 Connexion RAG Medianet</h1>
    </div>
    """, unsafe_allow_html=True)
    
    tab_login, tab_add_user = st.tabs(["Se connecter", "Ajouter un utilisateur"])

    # --- Onglet Connexion ---
    with tab_login:
        username = st.text_input("👤 Nom d'utilisateur", placeholder="Entrez votre nom d'utilisateur")
        password = st.text_input("🔒 Mot de passe", type="password", placeholder="Entrez votre mot de passe")

        if st.button("🚀 Se connecter", use_container_width=True):
            if username in AUTHORIZED_USERS:
                stored_hash = AUTHORIZED_USERS[username]["password"]
                if bcrypt.checkpw(password.encode(), stored_hash.encode()):
                    st.session_state.authenticated = True
                    st.session_state.username = username
                    st.session_state.all_conversations[username] = load_user_conversations(username)
                    st.session_state.all_conversations[username]["current_chat"] = False
                    save_user_conversations(username, st.session_state.all_conversations[username])
                    st.success("✅ Connexion réussie !")
                    st.rerun()
                else:
                    st.error("❌ Mot de passe incorrect.")
            else:
                st.error("❌ Utilisateur introuvable.")

    # --- Onglet Ajout d'utilisateur ---
    with tab_add_user:
         st.markdown("**ℹ️ Création d'utilisateur**")
    st.info(
        "La création d'utilisateurs se fait désormais après connexion, "
        "via le menu **Gestion des utilisateurs** (réservé aux administrateurs)."
    )

    st.stop()

# --- Utilisateur courant ---
user = st.session_state.username
if user not in st.session_state.all_conversations:
    st.session_state.all_conversations[user] = load_user_conversations(user)
user_state = st.session_state.all_conversations[user]

# --- Utilitaire ---
def check_data_folder():
    data_path = Path("data")
    data_path.mkdir(exist_ok=True)
    return list(data_path.glob("*.pdf"))

# --- Page principale ---
st.set_page_config(
    page_title="Assistant Intelligent RAG", 
    page_icon="🧠", 
    layout="wide",
    initial_sidebar_state="expanded"
)

# CSS amélioré
st.markdown("""
<style>
    /* Variables CSS */
    :root {
        --primary-color: #667eea;
        --secondary-color: #764ba2;
        --accent-color: #f093fb;
        --background-light: #f8fafc;
        --text-primary: #1a202c;
        --text-secondary: #4a5568;
        --border-color: #e2e8f0;
        --success-color: #48bb78;
        --warning-color: #ed8936;
        --error-color: #f56565;
    }
    
    /* Styles généraux */
    .main > div {
        padding-top: 1rem;
    }
    
    /* Header principal */
    .main-header {
        background: linear-gradient(135deg, var(--primary-color) 0%, var(--secondary-color) 100%);
        padding: 2.5rem;
        border-radius: 15px;
        margin-bottom: 2rem;
        text-align: center;
        box-shadow: 0 10px 30px rgba(102, 126, 234, 0.3);
        position: relative;
        overflow: hidden;
    }
    
    .main-header::before {
        content: '';
        position: absolute;
        top: 0;
        left: 0;
        right: 0;
        bottom: 0;
        background: url("data:image/svg+xml,%3Csvg width='60' height='60' viewBox='0 0 60 60' xmlns='http://www.w3.org/2000/svg'%3E%3Cg fill='none' fill-rule='evenodd'%3E%3Cg fill='%23ffffff' fill-opacity='0.1'%3E%3Ccircle cx='30' cy='30' r='2'/%3E%3C/g%3E%3C/g%3E%3C/svg%3E");
    }
    
    .main-header h1 {
        color: white;
        font-size: 3rem;
        font-weight: 700;
        margin: 0;
        text-shadow: 0 2px 4px rgba(0,0,0,0.1);
        position: relative;
        z-index: 1;
    }
    
    .main-header p {
        color: white;
        opacity: 0.95;
        font-size: 1.2rem;
        margin: 1rem 0 0 0;
        position: relative;
        z-index: 1;
    }
    
    /* Messages de chat */
    .chat-container {
        display: flex;
        flex-direction: column;
        gap: 1.5rem;
        margin-top: 2rem;
        max-height: 600px;
        overflow-y: auto;
        padding: 1rem;
        background: var(--background-light);
        border-radius: 15px;
        border: 1px solid var(--border-color);
    }
    
    .user-message, .assistant-message {
        padding: 1.5rem;
        border-radius: 15px;
        margin-bottom: 1rem;
        box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        animation: slideIn 0.3s ease-out;
    }
    
    .user-message {
        background: linear-gradient(135deg, #4f8cff 0%, #1e3c72 100%);
        color: #fff;
        margin-left: 15%;
        border-bottom-right-radius: 5px;
        border: 1.5px solid #4f8cff;
        box-shadow: 0 2px 10px rgba(79, 140, 255, 0.15);
    }
    
    .assistant-message {
        background: linear-gradient(135deg, #f3f3f3 0%, #e2e8f0 100%);
        color: #222;
        border: 1.5px solid #bfc9d9;
        margin-right: 15%;
        border-bottom-left-radius: 5px;
        box-shadow: 0 2px 10px rgba(191, 201, 217, 0.10);
    }
    
    .message-header {
        display: flex;
        align-items: center;
        margin-bottom: 1rem;
        font-weight: 600;
        font-size: 0.9rem;
    }
    
    .avatar {
        font-size: 1.2rem;
        margin-right: 0.5rem;
    }
    
    .label {
        opacity: 0.8;
    }
    
    .message-content {
        line-height: 1.6;
        font-size: 1rem;
    }
    
    .message-content h1, .message-content h2, .message-content h3 {
        color: var(--primary-color);
        margin-top: 1.5rem;
        margin-bottom: 0.5rem;
    }
    
    .message-content ul, .message-content ol {
        margin: 1rem 0;
        padding-left: 1.5rem;
    }
    
    .message-content li {
        margin-bottom: 0.5rem;
    }
    
    .message-content p {
        margin-bottom: 1rem;
    }
    
    .message-content strong {
        color: var(--primary-color);
        font-weight: 600;
    }
    
    @keyframes slideIn {
        from {
            opacity: 0;
            transform: translateY(20px);
        }
        to {
            opacity: 1;
            transform: translateY(0);
        }
    }
    
    /* Sidebar améliorée */
    .sidebar-section {
        background: transparent;
        padding: 1.5rem;
        border-radius: 12px;
        margin-bottom: 1.5rem;
        border: 1px solid var(--border-color);
        box-shadow: none;
    }
    
    .sidebar-section h3 {
        color: var(--primary-color);
        margin-bottom: 1rem;
        font-size: 1.1rem;
        font-weight: 600;
    }
    
    /* Boutons améliorés */
    .stButton > button {
        border-radius: 10px;
        border: none;
        padding: 0.75rem 1.5rem;
        font-weight: 500;
        transition: all 0.3s ease;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    }
    
    .stButton > button:hover {
        transform: translateY(-2px);
        box-shadow: 0 4px 12px rgba(0,0,0,0.15);
    }
    
    /* Input amélioré */
    .stTextInput > div > div > input {
        border-radius: 10px !important;
        border: 2px solid var(--border-color) !important;
        padding: 0.75rem !important;
        font-size: 1rem !important;
        transition: border-color 0.3s ease !important;
    }
    
    .stTextInput > div > div > input:focus {
        border-color: var(--primary-color) !important;
        box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1) !important;
    }
    
    /* Scrollbar personnalisée */
    .chat-container::-webkit-scrollbar {
        width: 8px;
    }
    
    .chat-container::-webkit-scrollbar-track {
        background: #f1f1f1;
        border-radius: 4px;
    }
    
    .chat-container::-webkit-scrollbar-thumb {
        background: var(--primary-color);
        border-radius: 4px;
    }
    
    .chat-container::-webkit-scrollbar-thumb:hover {
        background: var(--secondary-color);
    }
    
    /* Indicateurs de statut */
    .status-indicator {
        display: inline-flex;
        align-items: center;
        padding: 0.5rem 1rem;
        border-radius: 20px;
        font-size: 0.9rem;
        font-weight: 500;
        margin-bottom: 1rem;
    }
    
    .status-success {
        background: rgba(72, 187, 120, 0.1);
        color: var(--success-color);
        border: 1px solid rgba(72, 187, 120, 0.2);
    }
    
    .status-warning {
        background: rgba(237, 137, 54, 0.1);
        color: var(--warning-color);
        border: 1px solid rgba(237, 137, 54, 0.2);
    }
    
    .status-error {
        background: rgba(245, 101, 101, 0.1);
        color: var(--error-color);
        border: 1px solid rgba(245, 101, 101, 0.2);
    }
    
    /* Responsive */
    @media (max-width: 768px) {
        .main-header h1 {
            font-size: 2rem;
        }
        
        .user-message, .assistant-message {
            margin-left: 0;
            margin-right: 0;
        }
        
        .chat-container {
            max-height: 400px;
        }
    }
    
    /* Animation de frappe */
    .typing-animation {
        display: inline-block;
        animation: blink 1s infinite;
    }
    
    @keyframes blink {
        0%, 50% { opacity: 1; }
        51%, 100% { opacity: 0; }
    }
    
    /* Cards pour les fichiers */
    .file-card {
        background: transparent;
        border: 1px solid var(--border-color);
        border-radius: 8px;
        padding: 1rem;
        margin-bottom: 0.5rem;
        display: flex;
        align-items: center;
        transition: all 0.3s ease;
    }
    
    .file-card:hover {
        box-shadow: 0 4px 12px rgba(0,0,0,0.1);
        transform: translateY(-1px);
    }
    
    .file-icon {
        font-size: 1.5rem;
        margin-right: 1rem;
        color: var(--primary-color);
    }
    
    .file-info {
        flex: 1;
    }
    
    .file-name {
        font-weight: 500;
        color: var(--text-primary);
        margin-bottom: 0.2rem;
    }
    
    .file-size {
        font-size: 0.8rem;
        color: var(--text-secondary);
    }
    .sidebar-hr {
    border: none;
    border-top: 2px solid rgba(102, 126, 234, 0.10);
    margin: 18px 0 18px 0;
    height: 0;
    width: 100%;
    background: transparent;
}
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="main-header">
    <h1>🧠 Assistant Intelligent RAG</h1>
    <p>Votre expert en analyse de documents PDF alimenté par l'IA avancée</p>
</div>
""", unsafe_allow_html=True)

pdf_files = check_data_folder()
hist_col, chat_col = st.columns([1, 3], gap="large")

# --- Colonne de gauche (Sidebar) ---
with hist_col:
    # Informations utilisateur
    st.markdown(f"""
    <h3>👤 Utilisateur connecté</h3>
    <div class="status-indicator status-success">
        🟢 {user}
    </div>
    <hr class="sidebar-hr" />
    """, unsafe_allow_html=True)
    
    # Historique des conversations
    st.markdown('<h3>📚 Historique des conversations</h3>', unsafe_allow_html=True)
    
    # Recherche dans l'historique
    q = st.text_input("🔎 Rechercher dans l'historique", placeholder="mot clé question/réponse")
    sessions = user_state["conversations"]

    if q:
        qlow = q.lower()
        def match_session(sess, idx):
            label = f"Session {len(sessions) - idx} : {sess[0]['question'][:40]}" if sess else f"Session {len(sessions) - idx} : (vide)"
            if qlow in label.lower():
                return True
            for m in sess:
                if qlow in m['question'].lower() or qlow in m['response'].lower():
                    return True
            return False
        filtered = [s for idx, s in enumerate(sessions) if match_session(s, idx)]
    else:
        filtered = sessions

    if filtered:
        # Liste déroulante des sessions trouvées
        session_labels = [
            f"Session {len(filtered) - i} : {s[0]['question'][:40]}..." if s else f"Session {len(filtered) - i} : (vide)"
            for i, s in enumerate(reversed(filtered))
        ]
        selected_idx = st.selectbox(
            "Sélectionnez une session trouvée",
            options=list(range(len(session_labels))),
            format_func=lambda i: session_labels[i]
        )
        # Bouton pour charger la session dans le chat
        if st.button("🔄 Charger cette session dans le chat"):
            session = list(reversed(filtered))[selected_idx]
            user_state["conversation_history"] = copy.deepcopy(session)
            user_state["current_chat"] = True
            save_user_conversations(user, user_state)
            st.rerun()
    else:
        st.info("Aucun résultat pour cette recherche.")
    
        
        
    if user_state["conversations"]:
        for i, session in enumerate(reversed(user_state["conversations"])):
            first_q = session[0]['question'] if session else "(vide)"
            session_num = len(user_state['conversations']) - i
            
            if st.button(
                f"💬 Session {session_num}",
                key=f"session_{i}",
                help=f"Première question: {first_q[:60]}...",
                use_container_width=True
            ):
                user_state["conversation_history"] = copy.deepcopy(session)
                user_state["current_chat"] = True
                save_user_conversations(user, user_state)
                st.rerun()
    else:
        st.info("🔍 Aucune conversation enregistrée.")
    
    if st.button("✨ Nouvelle discussion", use_container_width=True, type="primary"):
        user_state["conversation_history"] = []
        user_state["current_chat"] = True
        save_user_conversations(user, user_state)
        st.rerun()
    
    st.markdown('<hr class="sidebar-hr" />', unsafe_allow_html=True)
    
    # Gestion des documents
    st.markdown('<h3>📄 Documents PDF</h3>', unsafe_allow_html=True)
    
    if pdf_files:
        st.markdown(f"""
        <div class="status-indicator status-success">
            ✅ {len(pdf_files)} fichier(s) disponible(s)
        </div>
        """, unsafe_allow_html=True)
        
        with st.expander("📋 Voir les fichiers", expanded=False):
            for pdf in pdf_files:
                st.markdown(f"""
                <div class="file-card">
                    <div class="file-icon">📘</div>
                    <div class="file-info">
                        <div class="file-name" style="color:#1e3c72;font-weight:bold;">{pdf.name}</div>
                        <div class="file-size">{pdf.stat().st_size // 1024} KB</div>
                    </div>
                </div>
                """, unsafe_allow_html=True)
    else:
        st.markdown("""
        <div class="status-indicator status-warning">
            ⚠️ Aucun fichier PDF trouvé
        </div>
        """, unsafe_allow_html=True)
    
    # Upload de fichiers
    uploaded_files = st.file_uploader(
        "📤 Uploader vos fichiers PDF",
        accept_multiple_files=True,
        type=['pdf'],
        help="Glissez-déposez ou cliquez pour sélectionner vos fichiers PDF"
    )
    
    if uploaded_files:
        data_path = Path("data")
        success_count = 0
        for uploaded_file in uploaded_files:
            MAX_MB = 20
            if hasattr(uploaded_file, "type") and uploaded_file.type not in ["application/pdf"]:
                st.error(f"{uploaded_file.name}: format non autorisé.")
                continue
            if uploaded_file.size > MAX_MB * 1024 * 1024:
                st.error(f"{uploaded_file.name}: trop volumineux (> {MAX_MB} Mo).")
                continue
            
            try:
                with open(data_path / uploaded_file.name, "wb") as f:
                    f.write(uploaded_file.getbuffer())
                success_count += 1
            except Exception as e:
                st.error(f"Erreur lors de l'upload de {uploaded_file.name}: {str(e)}")
        
        if success_count > 0:
            st.success(f"✅ {success_count} fichier(s) PDF sauvegardé(s) avec succès !")
            st.rerun()
    
    st.markdown('<hr class="sidebar-hr" />', unsafe_allow_html=True)
    
    # Statistiques
    st.markdown('<h3>📊 Statistiques</h3>', unsafe_allow_html=True)
    
    col1, col2 = st.columns(2)
    with col1:
        st.metric("Questions", user_state["question_count"], delta=None)
    with col2:
        st.metric("Sessions", len(user_state["conversations"]), delta=None)
    
    st.markdown('<hr class="sidebar-hr" />', unsafe_allow_html=True)
    
    # Conseils d'utilisation
    st.markdown('<h3>💡 Conseils d\'utilisation</h3>', unsafe_allow_html=True)
    
    tips = [
        "Soyez précis dans vos questions",
        "Utilisez des mots-clés pertinents",
        "Posez une question à la fois",
        "Reformulez si nécessaire"
    ]
    
    for tip in tips:
        st.markdown(f"✅ {tip}")
    
    st.markdown('<hr class="sidebar-hr" />', unsafe_allow_html=True)
    
    # Actions
    st.markdown('<h3>🛠️ Actions</h3>', unsafe_allow_html=True)
    
    if st.button("🗑️ Effacer l'historique", use_container_width=True):
        user_state.update({
            "conversation_history": [],
            "question_count": 0,
            "conversations": [],
            "current_chat": False
        })
        save_user_conversations(user, user_state)
        st.success("🧹 Historique effacé avec succès !")
        st.rerun()
    
    if st.button("🔓 Se déconnecter", use_container_width=True):
        st.session_state.authenticated = False
        st.session_state.username = None
        st.rerun()
        st.success("🔒 Déconnexion réussie !")
    with st.expander("🔑 Changer mon mot de passe"):
        cur_pwd = st.text_input("Mot de passe actuel", type="password", key="pwd_old")
        new_pwd = st.text_input("Nouveau mot de passe", type="password", key="pwd_new")
        new_pwd2 = st.text_input("Confirmer le nouveau mot de passe", type="password", key="pwd_new2")
        if st.button("Mettre à jour le mot de passe", use_container_width=True):
            users = load_users()
            udata = users.get(user)
            if not udata:
                st.error("Utilisateur introuvable.")
            else:
                stored_hash = udata["password"]
                if not bcrypt.checkpw(cur_pwd.encode(), stored_hash.encode()):
                    st.error("Mot de passe actuel incorrect.")
                elif len(new_pwd) < 6:
                    st.error("Le nouveau mot de passe doit contenir au moins 6 caractères.")
                elif new_pwd != new_pwd2:
                    st.error("Les mots de passe ne correspondent pas.")
                else:
                    users[user]["password"] = bcrypt.hashpw(new_pwd.encode(), bcrypt.gensalt()).decode()
                    save_users(users)
                    st.success("✅ Mot de passe mis à jour.")

        
    # --- Menu admin si utilisateur est admin ---
current_role = AUTHORIZED_USERS.get(user, {}).get("role", "user")
menu = st.sidebar.radio("📌 Menu", ["Chat", "Gestion des utilisateurs"]) if current_role == "admin" else "Chat"


# --- Gestion des utilisateurs ---
if menu == "Gestion des utilisateurs":
    with chat_col:
        st.title("👨‍💼 Gestion des utilisateurs")

        # Charger les utilisateurs
        users_data = load_users()
        
        search_query = st.text_input("🔎 Rechercher un utilisateur", key="search_user")
        if search_query:
            filtered_users = {u: p for u, p in users_data.items() if search_query.lower() in u.lower()}
        else:
            filtered_users = users_data

        # --- Tableau des utilisateurs ---
        st.subheader("📋 Liste des utilisateurs")
        header = st.columns([2, 1, 2, 1])
        header[0].markdown("**Utilisateur**")
        header[1].markdown("**Rôle**")
        header[2].markdown("**Créé le**")
        header[3].markdown("**Actions**")

        for uname, udata in filtered_users.items():
            role = udata.get("role", "user")
            created = udata.get("created_at", "—")

            c1, c2, c3, c4 = st.columns([2, 1, 2, 1])
            c1.write(f"**{uname}**")
            c2.write(role)
            c3.write(created)

            # Actions
            with c4:
                # Changer le rôle
                new_role = st.selectbox(
                    "Rôle",
                    ["user", "admin"],
                    index=1 if role == "admin" else 0,
                    key=f"role_select_{uname}"
                )
                if new_role != role:
                    udata["role"] = new_role
                    users_data[uname] = udata
                    save_users(users_data)
                    st.success(f"Rôle mis à jour pour {uname} → {new_role}")
                    st.rerun()

                # Supprimer
                disabled = (uname == user)  # éviter de se supprimer soi-même
                if st.button("❌ Supprimer", key=f"del_{uname}", disabled=disabled):
                    users_data.pop(uname, None)
                    save_users(users_data)
                    st.success(f"Utilisateur '{uname}' supprimé")
                    st.rerun()

        # --- Ajout d'un utilisateur ---
        st.subheader("➕ Ajouter un nouvel utilisateur")
        new_user = st.text_input("Nom d'utilisateur")
        new_pass = st.text_input("Mot de passe", type="password")
        
        role = st.selectbox("Rôle", ["user", "admin"])  # 👈 choix du rôle

        if st.button("Ajouter l'utilisateur"):
            if new_user and new_pass:
                hashed = bcrypt.hashpw(new_pass.encode(), bcrypt.gensalt()).decode()
                AUTHORIZED_USERS[new_user] = {
                    "password": hashed,
                    "role": role,  # 👈 rôle choisi
                    "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                }
                save_users(AUTHORIZED_USERS)
                st.success(f"✅ Utilisateur '{new_user}' ajouté avec succès (rôle: {role}) !")
                st.rerun()
            else:
                st.error("❌ Remplissez tous les champs.")
        st.markdown("---")

# --- Colonne de droite (Chat) ---
if menu == "Chat":

    if user_state["current_chat"]:
        with chat_col:
            st.markdown('<h2 style="color: var(--primary-color); margin-bottom: 1rem;">💬 Discussion en cours</h2>', unsafe_allow_html=True)
            
                        # --- Export .md ---
            if user_state["conversation_history"]:
                def history_to_md(hist):
                    out = ["# Conversation RAG\n"]
                    for t in hist:
                        out.append(f"**👤 Vous**\n\n{t['question']}\n")
                        out.append(f"**🤖 Assistant**\n\n{t['response']}\n")
                        out.append("---\n")
                    return "\n".join(out)

                md_data = history_to_md(user_state["conversation_history"]).encode("utf-8")
                fname = f"conversation_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
                st.download_button(
                    "📥 Exporter la discussion (.md)",
                    data=md_data,
                    file_name=fname,
                    mime="text/markdown"
                    )
                
                # Fonction utilitaire pour exporter en DOCX
                def history_to_docx(hist):
                    from io import BytesIO
                    from docx import Document
                    doc = Document()
                    doc.add_heading("Conversation RAG", 0)
                    for t in hist:
                        doc.add_heading("👤 Vous", level=2)
                        doc.add_paragraph(t['question'])
                        doc.add_heading("🤖 Assistant", level=2)
                        doc.add_paragraph(t['response'])
                        doc.add_paragraph("---")
                    buffer = BytesIO()
                    doc.save(buffer)
                    buffer.seek(0)
                    return buffer.getvalue()

                docx_data = history_to_docx(user_state["conversation_history"])
                st.download_button(
                    label="📄 Exporter en Word",
                    data=docx_data,
                    file_name=f"conversation_{user}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                )
                
                #export en pdf
                def history_to_pdf(history):
                    buffer = BytesIO()
                    c = canvas.Canvas(buffer, pagesize=letter)
                    width, height = letter
                    y = height - 40

                    for entry in history:
                        # Affiche la question
                        text = f"👤 Vous : {entry['question']}"
                        for line in text.split("\n"):
                            c.drawString(40, y, line)
                            y -= 15
                            if y < 40:
                                c.showPage()
                                y = height - 40
                        y -= 10
                        # Affiche la réponse
                        text = f"🤖 Assistant : {entry['response']}"
                        for line in text.split("\n"):
                            c.drawString(40, y, line)
                            y -= 15
                            if y < 40:
                                c.showPage()
                                y = height - 40
                        y -= 20  # espace entre Q/R

                    c.save()
                    pdf_data = buffer.getvalue()
                    buffer.close()
                    return pdf_data
                pdf_data = history_to_pdf(user_state["conversation_history"])
                st.download_button(
                        label="📄 Exporter en PDF",
                        data=pdf_data,
                        file_name=f"conversation_{user}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf",
                        mime="application/pdf"
    )

            # Affichage des messages (markdown structuré, gras, retours à la ligne)
            if user_state["conversation_history"]:
                for message in user_state["conversation_history"]:
                    st.markdown(f"**👤 Vous :**\n\n{message['question']}", unsafe_allow_html=False)
                    st.markdown(f"**🤖 Assistant :**\n\n{message['response']}", unsafe_allow_html=False)
            else:
                st.markdown("""
                <div style="text-align: center; padding: 3rem; color: #666;">
                    <h3>🚀 Prêt à commencer !</h3>
                    <p>Posez votre première question pour démarrer la conversation.</p>
                </div>
                """, unsafe_allow_html=True)

            # Zone de saisie
            user_input = st.chat_input(
                "💭 Posez votre question ici...",
                key="chat_input"
            )

            if user_input:
                # Ajouter le message utilisateur immédiatement
                user_state["conversation_history"].append({
                    "question": user_input,
                    "response": "",  # Temporaire
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                })
                # Traitement de la réponse
                with st.spinner("🧠 Analyse en cours..."):
                    try:
                    # Appel RAG
                        raw_resp = ask(user_input)
                        if isinstance(raw_resp, dict):
                            full_text = raw_resp.get('answer') or raw_resp.get('output') or str(raw_resp)
                        else:
                            full_text = str(raw_resp)
                        
                        # Ajout des sources si présentes
                        sources = extract_sources(raw_resp)
                        if sources:
                            src_txt = "\n\n---\n**📎 Sources**\n" + "\n".join(
                                f"- {n}" + (f" (p.{p})" if p is not None else "") for n, p in sources
                            )
                            full_text += src_txt

                        # Typing placeholder
                        typing_box = st.empty()
                        typing_box.markdown("**🤖 Assistant :** _écriture en cours..._")

                        # Streaming "visuel"
                        stream_box = st.empty()
                        assembled = ""
                        for chunk in full_text.split():
                            assembled += chunk + " "
                            stream_box.markdown(f"**🤖 Assistant :**\n\n{assembled}")
                            time.sleep(0.01)  # effet typing

                        typing_box.empty()  # retire l'indicateur

                        # MAJ état + sauvegarde
                        user_state["conversation_history"][-1]["response"] = full_text
                        user_state["question_count"] += 1
                        if len(user_state["conversation_history"]) == 1:
                            user_state["conversations"].append([])
                        user_state["conversations"][-1] = copy.deepcopy(user_state["conversation_history"])
                        save_user_conversations(user, user_state)
                        st.rerun()
                    except Exception as e:
                        error_msg = f"❌ Une erreur s'est produite: {str(e)}"
                        st.error(error_msg)
                        user_state["conversation_history"][-1]["response"] = error_msg
                        save_user_conversations(user, user_state)
                    
    else:
        with chat_col:
            # Compter les fichiers et conversations
            pdf_count = len(pdf_files)
            conv_count = len(user_state["conversations"])
            
            st.markdown(f"""
            <div style="text-align: center; padding: 4rem; background: transparent; border-radius: 15px; border: 1px solid #e2e8f0;">
                <h2 style="color: var(--primary-color); margin-bottom: 1rem;">🎯 Commencez votre session</h2>
                <p style="color: #666; font-size: 1.1rem; margin-bottom: 2rem;">
                    Sélectionnez une conversation existante ou démarrez une nouvelle discussion pour commencer à interagir avec vos documents.
                </p>
                <div style="display: flex; justify-content: center; gap: 1rem; flex-wrap: wrap;">
                    <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 1rem 2rem; border-radius: 10px; font-weight: 500;">
                        📚 {pdf_count} document(s) PDF disponible(s)
                    </div>
                    <div style="background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%); color: white; padding: 1rem 2rem; border-radius: 10px; font-weight: 500;">
                        💬 {conv_count} conversation(s) sauvegardée(s)
                    </div>
                </div>
            </div>
            """, unsafe_allow_html=True)

# Footer
st.markdown("---")
st.markdown("""
<div style="text-align: center; color: #666; padding: 2rem;">
    <p><strong>🚀 Assistant RAG Medianet - Propulsé par l'IA</strong></p>
    <p><small>Version 2.0 | Interface moderne avec formatage intelligent des réponses</small></p>
    <p><small>Développé avec ❤️ pour une expérience utilisateur optimale</small></p>
</div>
""", unsafe_allow_html=True)

# JavaScript pour améliorer l'expérience utilisateur
st.markdown("""
<script>
    // Auto-scroll vers le bas lors de nouveaux messages
    function autoScroll() {
        const chatContainer = document.querySelector('.chat-container');
        if (chatContainer) {
            chatContainer.scrollTop = chatContainer.scrollHeight;
        }
    }
    
    // Observer les changements dans le chat
    const observer = new MutationObserver(function(mutations) {
        mutations.forEach(function(mutation) {
            if (mutation.type === 'childList' && mutation.addedNodes.length > 0) {
                setTimeout(autoScroll, 100);
            }
        });
    });
    
    // Démarrer l'observation
    const chatContainer = document.querySelector('.chat-container');
    if (chatContainer) {
        observer.observe(chatContainer, { childList: true, subtree: true });
    }
    
    // Améliorer l'input de chat
    document.addEventListener('DOMContentLoaded', function() {
        const chatInput = document.querySelector('input[data-testid="chat-input"]');
        if (chatInput) {
            chatInput.addEventListener('keydown', function(e) {
                if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    // Le comportement d'envoi est géré par Streamlit
                }
            });
        }
    });
    
    // Animation d'apparition pour les nouveaux messages
    function animateNewMessages() {
        const messages = document.querySelectorAll('.user-message, .assistant-message');
        messages.forEach((message, index) => {
            if (!message.classList.contains('animated')) {
                message.style.opacity = '0';
                message.style.transform = 'translateY(20px)';
                setTimeout(() => {
                    message.style.transition = 'all 0.5s ease-out';
                    message.style.opacity = '1';
                    message.style.transform = 'translateY(0)';
                    message.classList.add('animated');
                }, index * 100);
            }
        });
    }
    
    // Appeler l'animation au chargement
    setTimeout(animateNewMessages, 500);
    
    // Améliorer les interactions avec les boutons
    document.addEventListener('click', function(e) {
        if (e.target.matches('.stButton > button')) {
            e.target.style.transform = 'scale(0.95)';
            setTimeout(() => {
                e.target.style.transform = '';
            }, 150);
        }
    });
</script>
""", unsafe_allow_html=True)