from setuptools import setup, find_packages

setup(
    name="data-quality-framework",
    version="1.0.0",
    description="Configuration-driven data quality validation engine",
    author="Rushit Shah",
    author_email="mailrushitshah@gmail.com",
    packages=find_packages(),
    install_requires=[
        "pyyaml>=6.0",
    ],
    extras_require={
        "airflow": ["apache-airflow>=2.8.0"],
        "dev": ["pytest>=7.4", "pytest-cov"],
    },
    python_requires=">=3.9",
)
