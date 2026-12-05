\# Centralized Digital Records Management System



\## Project Overview



This project is a Django-based digital records management system developed for a small fast-food business.



The application replaces paper-based recordkeeping with a centralized system for managing business documents, customer information, gift certificates, holiday orders, inventory, catering orders, and holiday store goods.



The system uses PostgreSQL for database storage and Django for application logic, authentication, and permission management.



\## Technology Stack



\- Python 3.14

\- Django 6.1.4

\- PostgreSQL 18

\- Psycopg 3

\- HTML, CSS, and Bootstrap

\- python-dotenv

\- Visual Studio Code



\## Main Features



\- Customer record management

\- Gift certificate creation and redemption tracking

\- Holiday order management

\- Holiday menu inventory tracking

\- Catering menu and order management

\- Holiday store goods inventory adjustments

\- Business document upload, search, and download

\- Role-based access using Django permissions



\## User Roles



The application supports three intended user roles:



\- Administrator

\- Manager

\- Employee



Access to application functions is controlled through Django authentication and model permissions.



\## Project Structure



```text

business-records-management/

│

├── config/

│   ├── settings.py

│   ├── urls.py

│   ├── asgi.py

│   └── wsgi.py

│

├── records/

│   ├── migrations/

│   ├── management/

│   │   └── commands/

│   │       └── seed\_sample\_data.py

│   ├── templates/

│   ├── admin.py

│   ├── apps.py

│   ├── forms.py

│   ├── models.py

│   ├── services.py

│   ├── tests.py

│   ├── urls.py

│   └── views.py

│

├── static/

├── templates/

├── media/

├── .env.example

├── .gitignore

├── requirements.txt

└── manage.py

```



The `media/` directory contains uploaded files at runtime and should not be committed to the repository.



\## Installation and Setup



\### 1. Clone the repository



```bash

git clone YOUR\_REPOSITORY\_URL

cd business-records-management

```



\### 2. Create a virtual environment



Windows PowerShell:



```powershell

python -m venv .venv

.\\.venv\\Scripts\\Activate.ps1

```



\### 3. Install dependencies



```powershell

pip install -r requirements.txt

```



\### 4. Configure environment variables



Copy `.env.example` to `.env`.



Windows PowerShell:



```powershell

Copy-Item .env.example .env

```



Update `.env` with a newly generated Django secret key and your local PostgreSQL database credentials.



Do not commit `.env` to GitHub.



\### 5. Create the PostgreSQL database



Create a PostgreSQL database and application user matching the values in `.env`.



The application database user needs access to the project database. To run Django's automated tests, it also needs permission to create a temporary test database.



\### 6. Apply database migrations



```powershell

python manage.py migrate

```



\### 7. Create an administrator account



```powershell

python manage.py createsuperuser

```



\### 8. Populate the database with sample data



```powershell

python manage.py seed\_sample\_data --username YOUR\_USERNAME

```



Replace `YOUR\_USERNAME` with an existing Django username.



The sample-data command creates fictional demonstration records. It does not require real customer or business information.



\### 9. Run the application



```powershell

python manage.py runserver

```



Open the local development address:



```text

http://127.0.0.1:8000/

```



\## Automated Testing



Run the application's automated tests:



```powershell

python manage.py test records

```



The test suite covers application service rules, including gift certificate redemptions, holiday order inventory and payments, catering transactions, inventory adjustments, form validation, and access restrictions.



The current development test run completed successfully with 25 tests passing.



\## Security and Data Handling



\- Database credentials and Django secret keys are stored in environment variables.

\- Uploaded business documents are excluded from version control.

\- Django authentication and permissions restrict access to protected functions.

\- Sample records use fictional information.

\- The project does not store payment card information.



Production deployment requires appropriate hosting configuration, secure secret management, backups, and operational security reviews.



\## DISCLAIMER



This repo contains the source code, migrations, sample data, and tests. It does NOT include the production database, business records, or sensitive information.
