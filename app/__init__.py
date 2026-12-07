# app/__init__.py
from flask import Flask
from app.config import Config
from app.extensions import db, login_manager, bcrypt
from app.models import Student


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Initialize Extensions
    db.init_app(app)
    login_manager.init_app(app)
    bcrypt.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(Student, int(user_id))

    # Register Blueprints (we will build these in Step 2)
    from app.blueprints.main import main_bp
    from app.blueprints.auth import auth_bp
    from app.blueprints.sync_api import sync_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(sync_bp, url_prefix="/api/state")

    with app.app_context():
        db.create_all()
        from app.seed import seed_initial_data
        seed_initial_data()

    return app