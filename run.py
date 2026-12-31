from waitress import serve

from app import create_app
from app.models import db

if __name__ == "__main__":
    app = create_app()
    with app.app_context():
        db.create_all()
    print("PlantPulse running at http://127.0.0.1:5000", flush=True)
    serve(app, host="127.0.0.1", port=5000, threads=12)
