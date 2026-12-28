# 🎓 EduNova – AI-Powered Learning Management System

**EduNova** is a modern, AI-powered Learning Management System (LMS) designed to simplify and enhance the learning and teaching experience through a centralized digital platform.

The application provides dedicated interfaces for **Students, Instructors, and Administrators**, allowing them to manage learning activities, organize educational resources, conduct assessments, monitor academic progress, and streamline academic administration.

EduNova combines modern web technologies with AI-assisted capabilities to create an interactive, scalable, and user-friendly educational environment.

## 🌐 Live Application

**Deployment Link:** [https://edunova-gamma-fawn.vercel.app/](https://edunova-gamma-fawn.vercel.app/)

Explore the deployed application and experience the EduNova learning platform.

## 📌 Project Overview

Traditional learning environments often require multiple platforms to manage courses, educational materials, assessments, student performance, and communication.

EduNova addresses this challenge by bringing these activities together into one centralized platform.

The application follows a role-based architecture, providing different functionalities based on the user's role.

### 👥 User Roles

**1. Student**
- Access enrolled courses and learning materials.
- View course-related information and resources.
- Attempt assessments and quizzes.
- Receive assessment results and feedback.
- Track learning progress.
- Access available practice activities.

**2. Instructor**
- Manage courses and educational content.
- Upload and organize learning materials.
- Create and manage assessments.
- Generate questions using AI-assisted functionality.
- Review and manage generated questions.
- Evaluate student performance.

**3. Administrator**
- Manage student and instructor accounts.
- Oversee platform activities.
- Manage application-level information.
- Monitor and maintain the learning environment.

## ✨ Key Features

- **Role-Based Authentication:** Separate access and experiences for Students, Instructors, and Administrators.
- **Course Management:** Organize courses and educational resources in one place.
- **Learning Material Management:** Support educational documents and learning resources.
- **Assessment Management:** Create and manage quizzes and timed assessments.
- **AI-Assisted Question Generation:** Generate assessment questions using an AI-powered integration.
- **Automatic Grading:** Evaluate supported assessment responses and provide results.
- **Student Progress Tracking:** Monitor learning activities and assessment performance.
- **Practice Environment:** Provide opportunities for students to improve their knowledge through practice activities.
- **Secure API Communication:** Integrate frontend and backend through REST APIs with JWT-based authentication.
- **Responsive User Interface:** Provide an accessible and consistent experience across different screen sizes.

## 🛠️ Technology Stack

EduNova is developed using a modern full-stack architecture.

### Frontend

| Technology | Purpose |
|---|---|
| React.js 18 | Building reusable UI components |
| Vite | Frontend development and build tool |
| JavaScript | Application logic |
| Tailwind CSS | Styling and responsive layouts |
| React Router | Client-side navigation |
| Axios | API communication |
| React Context API | Authentication and shared state management |

### Backend

| Technology | Purpose |
|---|---|
| Python | Backend programming language |
| FastAPI | Building RESTful APIs |
| Pydantic | Data validation and request/response schemas |
| SQLAlchemy 2.0 | Database ORM and query management |
| Alembic | Database migrations |
| HTTPX | HTTP communication with external services |

### Database

| Technology | Purpose |
|---|---|
| PostgreSQL | Relational database |
| Psycopg 3 | PostgreSQL database connectivity |

### Authentication & Security

- JSON Web Tokens (JWT) for authentication.
- Password hashing using bcrypt.
- Role-based access control.
- Protected API endpoints.
- Axios request and response interceptors.
- Token refresh and unauthorized-request handling.

### AI & Document Processing

| Technology | Purpose |
|---|---|
| OpenAI-compatible Chat API | AI-assisted question generation |
| PyPDF | PDF document processing |
| python-docx | Word document processing |
| python-pptx | PowerPoint document processing |
| openpyxl | Excel document processing |
| ReportLab | PDF generation |

### Development & Deployment Tools

- Visual Studio Code – Development environment.
- Git – Version control.
- GitHub – Source code management.
- Vercel – Frontend deployment.
- Environment Variables – Configuration management.

## 🏗️ Application Architecture

EduNova follows a client-server architecture in which the React frontend communicates with the FastAPI backend through RESTful APIs.

```text
              EDUNOVA APPLICATION
                       |
          +------------+------------+
          |                         |
     React Frontend             FastAPI Backend
          |                         |
     React Router              RESTful APIs
          |                         |
     Axios API Client          Pydantic Validation
          |                         |
     JWT Authentication       SQLAlchemy ORM
          |                         |
          +------------+------------+
                       |
                 PostgreSQL
                   Database
                       |
             AI & Document Services
```

### Authentication Workflow

1. Users enter their login credentials.
2. The frontend sends the authentication request to the backend.
3. FastAPI validates the credentials.
4. The backend generates a JWT upon successful authentication.
5. The frontend securely handles the authentication token.
6. Axios attaches the token to subsequent protected API requests.
7. The application provides access according to the authenticated user's role.

## 📂 Project Structure

The application is organized into separate frontend and backend modules.

```text
EduNova/
│
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── context/
│   │   ├── services/
│   │   │   └── api.js
│   │   ├── assets/
│   │   └── App.jsx
│   ├── package.json
│   └── vite.config.js
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── routes/
│   │   └── services/
│   ├── alembic/
│   └── requirements.txt
│
└── README.md
```

*Note: This is a representative project structure. Adjust directory names to match your actual GitHub repository.*

## ⚙️ Installation and Setup

Follow these steps to run EduNova locally.

### Prerequisites

Make sure the following tools are installed:

- Node.js and npm
- Python 3.10+
- PostgreSQL
- Git

### 1. Clone the Repository

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd EduNova
```

### 2. Frontend Setup

Navigate to the frontend directory:

```bash
cd frontend
npm install
```

Configure the frontend environment variables in a `.env` file:

```env
VITE_API_BASE_URL=http://localhost:8000
```

Start the development server:

```bash
npm run dev
```

### 3. Backend Setup

Navigate to the backend directory:

```bash
cd backend
```

Create and activate a virtual environment:

```bash
python -m venv .venv
```

For Windows:

```bash
.venv\Scripts\activate
```

Install the dependencies:

```bash
pip install -r requirements.txt
```

Configure the backend environment variables in a `.env` file. These should include your database connection string, JWT configuration, and AI service credentials where required.

### 4. Database Configuration

Create a PostgreSQL database named:

```sql
CREATE DATABASE edunova;
```

Configure the database connection in the backend environment.

Run the required database migrations if configured:

```bash
alembic upgrade head
```

### 5. Start the Backend Server

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

The backend API will be available at:

```text
http://127.0.0.1:8000
```

FastAPI interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

## 🔐 Environment Variables

The application uses environment variables to manage configuration and sensitive credentials.

**Frontend (`.env`)**

```env
VITE_API_BASE_URL=http://localhost:8000
```

**Backend (`.env`)**

Configure the following according to your backend implementation:

```env
DATABASE_URL=your_postgresql_connection_string
SECRET_KEY=your_secret_key
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
```

Add any required AI provider credentials separately.

**Important:** Never commit `.env` files, database passwords, API keys, or secret credentials to GitHub.

## 🚀 Deployment

The EduNova frontend is deployed using Vercel.

**Live Application:**  
https://edunova-gamma-fawn.vercel.app/

The deployed frontend communicates with the backend through the configured API base URL.

For a production deployment, ensure that:
- The backend API is hosted and accessible.
- The production database is configured.
- CORS allows requests from the deployed frontend domain.
- Production environment variables are correctly configured.
- API credentials and authentication secrets are kept private.

## 🎯 Project Objectives

- Build a centralized digital learning environment.
- Simplify academic and course management.
- Improve student learning through interactive assessments.
- Reduce manual effort through AI-assisted question generation.
- Provide instructors with tools to manage educational content.
- Enable administrators to oversee platform activities.
- Develop a scalable full-stack application using modern technologies.

## 🔮 Future Enhancements

- Advanced AI-powered personalized learning recommendations.
- Real-time student and instructor communication.
- Advanced analytics and performance dashboards.
- More interactive coding practice capabilities.
- Enhanced learning progress reports.
- Additional AI-assisted learning functionalities.

## 👩‍💻 Development

EduNova was developed as a full-stack application with an emphasis on modern frontend development, backend API integration, database management, authentication, and AI-assisted educational functionalities.

The project demonstrates practical implementation of full-stack development concepts, including component-based architecture, REST API development, database integration, secure authentication, and deployment workflows.

---

**EduNova – Empowering Smarter Learning Through Technology.** 🎓

