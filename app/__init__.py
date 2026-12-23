from flask import Flask, jsonify


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object('config.Config')
    if test_config is not None:
        app.config.update(test_config)

    @app.get('/api/health')
    def health():
        return jsonify(status='ok')

    return app
