# Mini Journal

A Flask app with a private journal, schedule and reminders for each user.

## Features
- Register and log in (hashed passwords)
- Journal entries, dated schedule items, reminders with done/undo
- Each user sees only their own data
- CSRF protection on all forms
- SQLite storage, created automatically

## Run locally
```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000

## Test
```bash
python -m unittest discover tests
```

## Deploy on PythonAnywhere
In a Bash console:
```bash
git clone https://github.com/rupasridesai/MiniJournal.git
cd MiniJournal
mkvirtualenv journal --python=python3.13
pip install -r requirements.txt
```
On the **Web** tab: add a new web app, choose **Manual configuration** with the same
Python version, set the virtualenv to `journal`, and replace the WSGI file contents with:
```python
import sys
sys.path.insert(0, "/home/YOUR_USERNAME/MiniJournal")
from app import app as application
```
Turn on **Force HTTPS**, then click **Reload**.
