from flask_cors import CORS
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_session import Session
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
migrate = Migrate()
login_manager = LoginManager()
cors = CORS()
# Sessions live in the database, not in the cookie: the OIDC tokens flask-pyoidc
# keeps in the session push a cookie past the browser's 4 KB limit.
server_session = Session()
