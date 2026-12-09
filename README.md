# United-States-Inclusion-Tracker-Capstone-Proposal
The United States Inclusion Tracker is a full-stack web application that is aimed at identifying factors from our datasets of people within the United States. These key factors point out people that may be considered underserved compared to others who're well off based off environmental factors. This is our Final Project, developed by Jacob Benoit and Jeremiah Jude. 

Jacob Benoit will handle the backend side of this application. In charge of the Ingestion script, Cloud Storage, Cleaning pipeline, SQLite schema, FastAPI endpoints, API tests (Pytest), etc. Architecture, API endpoint, design schema review.

Jeremiah Jude will handle the frontend side of this application. In charge of Streamlit pages, charts, filters, CSV export, GitHub Actions CI/CD. Design work involving Architecture, dashboard, wireframes, API contract review, etc.

Planning:
We aim to create a successful application that fulfills our research. Once we finalize our data gathering, we will start the structure of the code within this codespace. We have a few milestone checkpoints for our project. Prerequisite: Our directory folders should be pre-set up, etc.

Our first milestone is to collect all data we need in order to start the development of the web application. Once the data is gathered and finalized, we aim to start the frontend and backend development of the code, using SQLite and FastAPI endpoints, along with creating a web server with Streamlit and implementing filters, CSV exports, and charts that help contribute to the designing/visualization of our project.

CRUD Endpoints:
GET /states - list countries with region and income group.
GET /states/{code} - One state's indicators across years.
GET /indicators - available indicators and their descriptions
etc.


Directory Instructions:

src/task_manager/(three different folders under task_manager)
src/task_manager/data
src/task_manager/frontend
src/task_manager/backend
src/docs
src/diagrams



## Project Structure

```
Final Project/
├── docs/
├── src/
│   └── task_manager/
│       ├── backend/
│       └── frontend/
│           ├── __init__.py
│           └── dashboard.py
├── tests/
├── .gitignore
├── README.md
└── requirements.txt
```
