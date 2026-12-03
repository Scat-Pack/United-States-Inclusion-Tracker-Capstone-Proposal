# Global-Financial-Inclusion-Tracker-Capstone-Proposal
The United States Inclusion Tracker is a full-stack web application that is aimed at showing who is left out of the formal financial system and whether the gap is closing or not. This is our Final Project, developed by Jacob Benoit and Jeremiah Jude.

Jacob Benoit will handle the backend side of this application. In charge of the Ingestion script, Cloud Storage, Cleaning pipeline, SQLite schema, FastAPI endpoints, API tests (pytests), etc. Architecture, API endpoint, design schema review.

Jeremiah Jude will handle the frontend side of this application. In charge of Streamlit pages, charts, filters, CSV export, GitHub Actions CI/CD. Design work involving Architecture, dashboard, wireframes, API contract review, etc.

Planning:
We aim to create a successful application that fulfills our research. Once we finalize our data gathering, we will start the structure of code within this codespace.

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



