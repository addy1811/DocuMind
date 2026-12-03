import os
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")   
from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import load_dotenv

load_dotenv()

class Settings(BaseSettings):
    ANTHROPIC_API_KEY : str = ""
    ANTHROPIC_BASE_URL : str = ""
    LLM_MODEL : str = "claude-sonnet-5-5"      # strong model: hard questions
    SMALL_MODEL : str = "claude-haiku-5-5"      # cheap model: easy questions
    JUDGE_MODEL : str = "claude-sonnet-5-5"
    LLM_EFFORT : str = ""                       
    MAX_ANSWER_TOKENS : int = 8000

    # cost
    ROUTING : bool = True          # easy questions -> SMALL_MODEL
    CASCADE : bool = True          # small model unsure -> retry once on LLM_MODEL
    PROMPT_CACHE : bool = True     # cache_control on the stable prefix (tools + system)
    ANSWER_CACHE_TTL : int = 3600  # seconds; 0 disables the answer cache
    ANSWER_CACHE_SIZE : int = 512

    # guardrails
    GUARD_INPUT : bool = True
    GUARD_OUTPUT : bool = True
    RATE_ASK_PER_MIN : int = 10
    RATE_ASK_PER_DAY : int = 200
    RATE_UPLOAD_PER_HOUR : int = 10

    # agent
    AGENT_MAX_STEPS : int = 5
    
    SECRET_KEY : str = ""
    JWT_ALGO : str = "HS256"
    JWT_EXP_MIN: int = 60 * 24 * 7 
    
    GOOGLE_CLIENT_ID : str = ""
    GOOGLE_CLIENT_SECRET : str = ""
    GOOGLE_REDIRECT_URL : str = ""
    FRONTEND_URL : str = "http://localhost:5173"   
    
    UPLOAD_FOLDER : str = os.path.join(os.path.dirname(__file__),"uploads")
    MAX_LENGTH : int= 16 
    ALLOWED_EXT : set = {"pdf"}
    
    CHROMA_DIR : str =  os.path.join(os.path.dirname(__file__) , "vectorstore")

    AVATAR_FOLDER : str = os.path.join(os.path.dirname(__file__), "avatars")
    MAX_AVATAR_KB : int = 2048
    RATE_PROFILE_PER_HOUR : int = 30   
    
    PIECE_SIZE : int= 1200  
    PIECE_OVERLAP : int | None = None  
    TOP_K_RES : int = 5
    
    HYBRID_SEARCH : bool = True     
    RERANK : bool = False
    NEIGHBORS : int = 2           
    MIN_RERANK : float | None = None
    MAX_DISTANCE : float = 0.8
    RELEVANCE_MAX_DISTANCE : float | None = 0.75 
    MMR_LAMBDA : float = 0.7
    FETCH_K : int = 20
    
    DATABASE_URL : str = ""
    
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")  
    
    
settings = Settings()