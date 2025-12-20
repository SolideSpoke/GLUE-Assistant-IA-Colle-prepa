import reflex as rx
import asyncio
import datetime
import uuid
import httpx

# ==============================================================================
# MODÈLES DE DONNÉES
# ==============================================================================

class Message(rx.Model):
    text: str
    is_user: bool
    created_at: str

class ChatSession(rx.Model):
    id: str
    title: str
    messages: list[Message] = []
    specialite: str
    updated_at: str

# ==============================================================================
# ÉTAT (STATE)
# ==============================================================================

class State(rx.State):
    # --- Config ---
    api_url: str = "http://localhost:8000/api/chat"
    
    # --- Données ---
    specialite: str = "MP"
    username: str = "Alice"
    sessions: list[ChatSession] = []
    current_session_id: str = ""
    
    # --- UI ---
    question: str = ""
    is_loading: bool = False
    mode_reflexion: bool = False
    show_chat: bool = False
    error_msg: str = ""

    # --- COMPUTED VARS ---
    
    @rx.var
    def current_session(self) -> ChatSession:
        for session in self.sessions:
            if session.id == self.current_session_id:
                return session
        return ChatSession(id="temp", title="Chargement...", messages=[], specialite="MP", updated_at="")

    # --- Actions ---

    def start_session(self):
        if self.specialite:
            self.create_new_chat()
            self.show_chat = True

    def return_home(self):
        """Retourne à la page d'accueil pour changer de spécialité."""
        self.show_chat = False

    def create_new_chat(self):
        """Crée une nouvelle session avec le format de titre demandé."""
        new_id = str(uuid.uuid4())
        titre_session = f"Colle {self.specialite} - {datetime.datetime.now().strftime('%H:%M')}"
        new_session = ChatSession(
            id=new_id,
            title=titre_session,
            messages=[],
            specialite=self.specialite,
            updated_at=datetime.datetime.now().isoformat()
        )
        
        self.sessions.insert(0, new_session)
        self.current_session_id = new_id
        self.question = ""

    def delete_session(self, session_id: str):
        """Supprime une session et gère la navigation après suppression."""
        self.sessions = [s for s in self.sessions if s.id != session_id]
        
        if self.current_session_id == session_id:
            if len(self.sessions) > 0:
                self.current_session_id = self.sessions[0].id
            else:
                self.current_session_id = ""
                self.show_chat = False

    def select_session(self, session_id: str):
        self.current_session_id = session_id

    def set_reflexion(self, value: bool):
        self.mode_reflexion = value

    def _get_current_session_index(self) -> int:
        for i, session in enumerate(self.sessions):
            if session.id == self.current_session_id:
                return i
        return -1

    async def interact_with_agent(self):
        if self.question.strip() == "": return
        
        self.is_loading = True
        self.error_msg = ""
        current_q = self.question
        
        idx = self._get_current_session_index()
        if idx == -1:
            self.is_loading = False
            return

        # 1. Ajout message Utilisateur (Optimiste)
        user_msg = Message(text=current_q, is_user=True, created_at=datetime.datetime.now().isoformat())
        self.sessions[idx].messages.append(user_msg)
        self.question = "" 
        yield 

        # 2. Appel au Backend Flask
        try:
            # Préparation des données
            payload = {
                "message": current_q,
                "specialite": self.sessions[idx].specialite,
                "username": self.username,
                "mode_reflexion": self.mode_reflexion,
                # On envoie l'historique si on veut que le back soit stateless (optionnel ici car l'orchestrator a une mémoire)
                "history": [{"role": "user" if m.is_user else "assistant", "content": m.text} for m in self.sessions[idx].messages]
            }
            
            async with httpx.AsyncClient() as client:
                # Timeout long car les LLM locaux peuvent être lents
                response = await client.post(
                    self.api_url, 
                    json=payload, 
                    timeout=120.0 
                )
                response.raise_for_status()
                data = response.json()
                ai_text = data.get("response", "Erreur: Réponse vide du serveur.")

            # 3. Ajout message IA
            # Remplacement des délimiteurs LaTeX pour compatibilité avec Reflex/KaTeX
            ai_text = ai_text.replace(r"\(", "$").replace(r"\)", "$")
            ai_text = ai_text.replace(r"\[", "$$").replace(r"\]", "$$")

            ai_msg = Message(text=ai_text, is_user=False, created_at=datetime.datetime.now().isoformat())
            self.sessions[idx].messages.append(ai_msg)

        except httpx.RequestError as e:
            self.error_msg = f"Impossible de contacter le serveur Backend. Est-il lancé ? ({e})"
        except Exception as e:
            self.error_msg = f"Erreur : {str(e)}"
        
        finally:
            self.is_loading = False


# ==============================================================================
# COMPOSANTS UI
# ==============================================================================

def loading_bubble():
    return rx.box(
        rx.hstack(
            rx.spinner(color="indigo", size="1"),
            rx.text("L'agent rédige...", size="2", color="lightgray"),
            spacing="2", align="center"
        ),
        background_color=rx.color("gray", 3),
        padding="1em", border_radius="1em", width="fit-content", align_self="start", margin_y="0.5em",
    )

def chat_bubble(message: Message):
    return rx.box(
        rx.markdown(
            message.text,
        ),
        background_color=rx.cond(message.is_user, rx.color("indigo", 9), rx.color("gray", 3)),
        color="white",
        padding_x="1em", padding_y="0.5em", border_radius="1em",
        max_width="80%",
        align_self=rx.cond(message.is_user, "end", "start"),
        margin_y="0.5em",
    )

def sidebar_item(session: ChatSession):
    return rx.hstack(
        rx.button(
            rx.hstack(
                rx.icon("message-square", size=16),
                rx.text(session.title, size="2", truncate=True),
                width="100%", align="center", spacing="2"
            ),
            variant="ghost",
            color_scheme="gray",
            flex="1",
            justify="start",
            padding="0",
            height="100%",
            on_click=lambda: State.select_session(session.id),
            background_color="transparent",
            _hover={"background_color": "transparent"},
        ),
        rx.button(
            rx.icon("trash-2", size=16),
            on_click=lambda: State.delete_session(session.id),
            variant="ghost",
            color_scheme="gray",
            size="1",
            padding="0.5em",
            opacity="0.7",
            _hover={
                "opacity": "1", 
                "color": "var(--red-9)", 
                "background_color": "var(--red-3)"
            },
        ),

        # --- STYLE DU CONTENEUR ---
        width="100%",
        align="center",
        spacing="2",
        border_radius="12px", 
        
        padding_x="0.8em",
        padding_y="0.5em",
        margin_y="2px",

        background_color=rx.cond(
            State.current_session_id == session.id,
            rx.color("gray", 4),
            "transparent"
        ),
        _hover={
            "background_color": rx.cond(
                State.current_session_id == session.id,
                rx.color("gray", 4),
                rx.color("gray", 3)
            )
        }
    )

def sidebar():
    return rx.vstack(
        rx.button(
            "+ Nouveau Chat", 
            on_click=State.create_new_chat, 
            width="100%", 
            variant="outline", 
            color_scheme="indigo", 
            margin_bottom="1em"
        ),
        
        rx.text("Historique", size="1", color=rx.color("gray", 10), weight="bold", padding_left="0.5em"),
        
        rx.vstack(
            rx.foreach(State.sessions, sidebar_item),
            width="100%", 
            spacing="1", 
            overflow_y="auto", 
            flex="1",
            padding_right="0.5em"
        ),
    
        rx.divider(margin_y="1em"),
        rx.button(
            rx.hstack(rx.icon("arrow-left"), rx.text("Changer de filière")),
            on_click=State.return_home,
            width="100%",
            variant="ghost",
            color_scheme="red",
        ),
        width="260px",
        height="100%", 
        padding="1em", 
        background_color=rx.color("gray", 2),
        border_right=f"1px solid {rx.color('gray', 4)}", 
        display=["none", "none", "flex", "flex"],
    )

def main_chat_area():
    return rx.vstack(
        rx.hstack(
            rx.heading(State.current_session.title, size="3", color=rx.color("gray", 11)),
            rx.spacer(),
            rx.cond(State.error_msg != "", rx.callout(State.error_msg, icon="alert_triangle", color_scheme="red", size="1")),
            width="100%", padding="1em", border_bottom=f"1px solid {rx.color('gray', 3)}", align="center"
        ),
        rx.vstack(
            rx.foreach(State.current_session.messages, chat_bubble),
            rx.cond(State.is_loading, loading_bubble()),
            flex="1", width="100%", max_width="900px", align_self="center", overflow_y="auto", padding="2em",
        ),
        rx.box(
            rx.vstack(
                rx.text_area(
                    placeholder=f"Parler à l'examinateur {State.specialite}...",
                    value=State.question, on_change=State.set_question,
                    min_height="50px", max_height="200px", variant="soft", radius="large", bg="transparent",
                    width="100%", auto_grow=True, padding="0", _focus={"outline": "none", "boxShadow": "none"},
                ),
                
                rx.hstack(
                    rx.spacer(),
                    
                    # --- MODE RÉFLEXION ---
                    rx.hstack(
                        rx.text(
                            "Mode Réflexion", 
                            size="2", 
                            weight="bold", 
                            color=rx.cond(State.mode_reflexion, rx.color("indigo", 9), rx.color("gray", 10))
                        ),
                        rx.switch(
                            checked=State.mode_reflexion, 
                            on_change=State.set_reflexion, 
                            color_scheme="indigo",
                            size="2",
                            high_contrast=True
                        ),
                        align="center", 
                        spacing="2", 
                        background_color=rx.cond(State.mode_reflexion, rx.color("indigo", 3), rx.color("gray", 4)), 
                        padding_x="1em", 
                        padding_y="0.5em",
                        border_radius="12px",
                        
                        cursor="pointer",
                        border=f"1px solid {rx.cond(State.mode_reflexion, rx.color('indigo', 9), 'transparent')}",
                        transition="all 0.2s ease"
                    ),
                    
                    # Bouton Envoyer
                    rx.button(
                        rx.icon("send-horizontal", size=18),
                        on_click=State.interact_with_agent, loading=State.is_loading,
                        size="3",
                        variant="solid", 
                        radius="full", 
                        color_scheme="indigo",
                    ),
                    width="100%", align="center", padding_top="0.5em", spacing="3"
                ),
                spacing="2", width="100%",
            ),
            width="100%", max_width="800px", margin_x="auto", margin_bottom="2em", padding="1em",
            border_radius="1.5em", background_color=rx.color("gray", 3), border=f"1px solid {rx.color('gray', 5)}",
        ),
        height="100vh", width="100%", background_color=rx.color("gray", 1),
    )

# ==============================================================================
# LANDING PAGE
# ==============================================================================

def landing_page():
    liste_filieres = ["ATS", "MP", "MPI", "PC", "PSI", "PT", "TPC", "TSI"]
    
    return rx.vstack(
        rx.heading("GLUE", size="9", weight="bold", line_height="1", color=rx.color("gray", 12)),
        rx.heading("PRÉPA ASSISTANT", size="9", weight="bold", color_scheme="indigo", line_height="1"),
        rx.text("Votre partenaire d'excellence pour réussir vos colles.", font_size="1.5em", color=rx.color("gray", 10), margin_y="2em"),
        
        rx.hstack(
            rx.text("🎓 Je suis en classe de", font_size="2em", weight="bold", white_space="nowrap", color=rx.color("gray", 12)),
            rx.select(
                liste_filieres, 
                value=State.specialite, 
                on_change=State.set_specialite, 
                size="3", 
                variant="soft", 
                radius="large", 
                width="150px", 
                font_size="1.5em", 
                font_weight="bold", 
                color_scheme="indigo"
            ),
            align="center", spacing="4"
        ),

        rx.hstack(
            rx.text("👤 Je m'appelle", font_size="2em", weight="bold", white_space="nowrap", color=rx.color("gray", 12)),
            rx.input(
                value=State.username,
                on_change=State.set_username,
                placeholder="Votre prénom",
                size="3",
                variant="soft",
                radius="large",
                width="250px",
                font_size="1.5em",
                font_weight="bold",
                color_scheme="indigo"
            ),
            align="center", spacing="4", margin_top="1em"
        ),
        
        rx.button("Commencer la session →", on_click=State.start_session, size="4", variant="solid", color_scheme="indigo", margin_top="3em", high_contrast=True),
        height="100vh", 
        width="100%", 
        justify="center", 
        align="center",
        background_color=rx.color("gray", 1)
    )

def index():
    return rx.cond(
        State.show_chat,
        rx.hstack(sidebar(), main_chat_area(), height="100vh", width="100%", spacing="0"),
        landing_page()
    )

app = rx.App(
    theme=rx.theme(appearance="dark", accent_color="indigo", radius="large"),
    stylesheets=[
        "https://cdn.jsdelivr.net/npm/katex@0.16.0/dist/katex.min.css",
    ],
)
<<<<<<< HEAD
<<<<<<< HEAD
app.add_page(index)
=======
app.add_page(index, title="Glue - Prépa Assistant")
>>>>>>> 6b444db (feat(Web): Ajout du backend + connexion back et front + correction mineur sur le front (LaTex/UI). A check : Pour le mode reflexion regarder si c'est fait correctement.)
=======
app.add_page(index, title="Glue - Prépa Assistant")
>>>>>>> 147af005227cb1f3a6108bac9bf2c9f2c235603c
