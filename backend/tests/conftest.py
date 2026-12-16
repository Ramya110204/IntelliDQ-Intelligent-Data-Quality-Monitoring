"""Pytest fixtures and controlled synthetic datasets for IntelliDQ testing."""

from io import BytesIO
import os
import tempfile
import pandas as pd
import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

User = get_user_model()


@pytest.fixture(autouse=True)
def temp_media_root(settings, tmp_path):
    """Isolate uploaded dataset files and reports in a temporary directory during tests."""
    settings.MEDIA_ROOT = tmp_path / "test_media"
    settings.MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
    return settings.MEDIA_ROOT


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def analyst_user(db):
    return User.objects.create_user(
        username="analyst1",
        email="analyst1@intellidq.test",
        password="StrongPassword123!",
        role=User.Role.ANALYST,
    )


@pytest.fixture
def other_user(db):
    return User.objects.create_user(
        username="analyst2",
        email="analyst2@intellidq.test",
        password="StrongPassword123!",
        role=User.Role.ANALYST,
    )


@pytest.fixture
def viewer_user(db):
    return User.objects.create_user(
        username="viewer1",
        email="viewer1@intellidq.test",
        password="StrongPassword123!",
        role=User.Role.VIEWER,
    )


@pytest.fixture
def admin_user(db):
    return User.objects.create_user(
        username="admin1",
        email="admin1@intellidq.test",
        password="StrongPassword123!",
        role=User.Role.ADMIN,
    )


@pytest.fixture
def controlled_dirty_csv_file() -> SimpleUploadedFile:
    """
    Controlled dataset with known quality issues:
    - 2 missing values (age, income)
    - 1 exact duplicate row (row 1 repeated)
    - 1 invalid non-numeric value in income ("bad_num")
    - 1 out-of-range negative age (-5)
    - 1 malformed email ("not-an-email")
    - inconsistent date formats (YYYY-MM-DD vs MM/DD/YYYY)
    - inconsistent categorical casing/whitespace ("Engineering", "engineering", "ENGINEERING ")
    - 1 extreme multivariate numeric anomaly (age=45, income=950000, score=9999)
    """
    csv_content = (
        "emp_id,age,income,score,department,hire_date,email\n"
        "101,28,52000,78,Engineering,2022-01-15,alice@corp.com\n"
        "102,34,64000,85,Sales,2021-06-20,bob@corp.com\n"
        "102,34,64000,85,Sales,2021-06-20,bob@corp.com\n"
        "103,,58000,81,engineering,03/14/2020,carol@corp.com\n"
        "104,41,bad_num,88,Marketing,2019-11-05,dave@corp.com\n"
        "105,-5,47000,74,ENGINEERING ,2023-02-10,not-an-email\n"
        "106,30,55000,80,Sales,2022-07-18,frank@corp.com\n"
        "107,36,,83,Engineering,2020-09-01,grace@corp.com\n"
        "108,29,51000,79,Marketing,2021-04-12,heidi@corp.com\n"
        "109,32,60000,82,Sales,2022-08-22,ivan@corp.com\n"
        "110,38,67000,87,Engineering,2018-12-01,judy@corp.com\n"
        "111,45,950000,9999,Marketing,2017-05-19,mallory@corp.com\n"
    )
    return SimpleUploadedFile("employees_dirty.csv", csv_content.encode("utf-8"), content_type="text/csv")


@pytest.fixture
def controlled_xlsx_file() -> SimpleUploadedFile:
    df = pd.DataFrame(
        {
            "customer_id": [1, 2, 3, 4, 5, 6, 7, 8],
            "age": [25, 32, 41, 29, 36, 44, 31, 27],
            "spend": [120.5, 210.0, 185.0, 140.0, 230.0, 195.0, 160.0, 150.0],
            "region": ["North", "South", "East", "West", "North", "South", "East", "West"],
        }
    )
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False)
    buf.seek(0)
    return SimpleUploadedFile(
        "customers.xlsx",
        buf.read(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@pytest.fixture
def drifted_csv_file() -> SimpleUploadedFile:
    """Shifted dataset with large mean shift, category shift, and higher missingness."""
    rows = ["customer_id,age,spend,region"]
    for i in range(1, 31):
        age = 55 + (i % 10)
        spend = "" if i % 4 == 0 else str(950 + i * 25)
        region = "West" if i % 5 != 0 else "North"
        rows.append(f"{i},{age},{spend},{region}")
    return SimpleUploadedFile(
        "customers_drifted.csv",
        "\n".join(rows).encode("utf-8"),
        content_type="text/csv",
    )
