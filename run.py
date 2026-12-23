"""Development entry point for v2 Phase 1."""
from app import create_app
from app.config import Config
from app.extensions import db

app = create_app(Config)

with app.app_context():
    db.create_all()                 # dev convenience; production uses `flask db upgrade`

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001, debug=False)
