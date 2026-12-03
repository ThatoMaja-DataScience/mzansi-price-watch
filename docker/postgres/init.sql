-- Runs once when the Postgres container is first created.
-- One server, two databases: the warehouse, and Airflow's own metadata.
create user airflow with password 'airflow';
create database airflow owner airflow;
