To get the project running locally, clone the repository first and then run the FastAPI backend and React frontend in two separate terminals.

1. Clone the repo and start the backend:

powershell

git clone https://github.com/springboardmentor3214x/Market--Team-2.git

cd Market--Team-2

python -m venv venv

.\venv\Scripts\Activate.ps1

pip install -r requirements.txt

python main.py

This starts the API at http://127.0.0.1:8000. You don't need to configure a database just to get started - by default, config.py creates a local SQLite file (stock_research_db.sqlite) and sets up the tables automatically. If you want to use PostgreSQL instead, copy .env.example to .env and add your DATABASE_URL.

2. Open a second terminal and start the frontend:

powershell

cd Market--Team-2

npm install

npm run dev

Once that finishes, open http://localhost:5173 in your browser. The frontend automatically points to http://127.0.0.1:8000 (configured in src/services/api.js, or you can override it with VITE_API_URL).
