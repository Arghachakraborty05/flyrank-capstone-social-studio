from dotenv import load_dotenv
from fastapi import FastAPI

from app.database import Base, engine
from app.routers import posts, publish, variants

load_dotenv()

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Social Media Studio")
app.include_router(posts.router)
app.include_router(variants.router)
app.include_router(publish.router)