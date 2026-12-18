"""
app.py - Entry point for the South Indian Wedding Jewellery web application.

Run locally during development:
    python app.py
Then open http://127.0.0.1:5000 in your browser.
"""
from dotenv import load_dotenv
load_dotenv()
from flask import Flask,render_template

from config import Config
from routes.admin import admin_bp
from routes.main import main_bp


def create_app(test_config=None):
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    # Register public storefront routes and protected admin routes.
    app.register_blueprint(main_bp)
    app.register_blueprint(admin_bp)

    @app.errorhandler(404)
    def page_not_found(_error):
        return render_template("404.html"), 404

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
