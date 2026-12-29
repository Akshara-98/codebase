from flask import Flask, jsonify, render_template
from app.config import Config
from app.extensions import db, migrate, cors


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_object(config_class)

    db.init_app(app)
    migrate.init_app(app, db)
    cors.init_app(app, supports_credentials=True)

    from app.routes.auth_routes import auth_bp
    from app.routes.repository_routes import repo_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(repo_bp)

    @app.route("/", methods=["GET"])
    def index():
        return render_template("index.html")

    @app.route("/health", methods=["GET"])
    def health():
        return jsonify({"status": "ok", "service": "Codebase Tour Guide"}), 200

    with app.app_context():
        db.create_all()

    return app
