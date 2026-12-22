import json, os, secrets, sys, tempfile
from sqlalchemy import create_engine, text
from ci_postgres_roles import database, command, ROOT, provision, provision_roles
from agentic_company.db_role_config import DB_ROLE_FILES

with database() as (owner, port), tempfile.TemporaryDirectory() as home:
    env={"PATH":os.environ["PATH"],"HOME":home,"PYTHONPATH":str(ROOT/"apps/api"),"DATABASE_URL":owner}
    command(sys.executable,"-m","alembic","-c","apps/api/alembic.ini","upgrade","head",environment=env,timeout=180)
    provision(owner)
    urls={role:f"postgresql+psycopg://{role}:{secrets.token_hex(24)}@127.0.0.1:{port}/agentic_company" for role in DB_ROLE_FILES.values()}
    provision_roles(owner,urls,ROOT/"scripts/db_role_grants.sql")
    observed={}
    for role,url in sorted(urls.items()):
        engine=create_engine(url,hide_parameters=True)
        try:
            with engine.connect() as conn:
                assert conn.scalar(text("SELECT current_user"))==role
                perms=[p for p in ("SELECT","INSERT","UPDATE","DELETE","TRUNCATE","REFERENCES","TRIGGER")
                       if conn.scalar(text("SELECT has_table_privilege(current_user, 'public.published_config_contracts', :p)"),{"p":p})]
                observed[role]=perms
                assert perms==(["SELECT","INSERT"] if role=="agentic_company_api" else [])
        finally:
            engine.dispose()
    print(json.dumps({"status":"PASS","role_count":len(observed),"privileges":observed},indent=2),flush=True)
