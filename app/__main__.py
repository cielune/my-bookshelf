"""Run with `python -m app`. Listens on 127.0.0.1 unless HOST is configured."""
from app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host=app.config["HOST"], port=int(app.config["PORT"]))
