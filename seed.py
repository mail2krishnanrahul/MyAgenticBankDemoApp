"""
Seed script: Creates all tables, loads mock customers, and pre-loads policy versions.
Run once before starting the server: py seed.py
Re-running is safe — customers are upserted, policies are reloaded.
"""
import asyncio
import json
from pathlib import Path


async def seed():
    from app.database import init_db, AsyncSessionLocal
    from app.models.customer import Customer
    from app.core import policy_engine
    from sqlalchemy import select, delete

    print("Creating / updating database tables...")
    await init_db()
    print("[OK] Tables created/verified")

    async with AsyncSessionLocal() as session:

        # ── Customers ────────────────────────────────────────────────────────
        print("\nSeeding customers...")
        customers_path = Path("mock_data/customers.json")
        with open(customers_path) as f:
            customers_data = json.load(f)

        for c in customers_data:
            # Upsert: delete then re-insert so enriched data always wins
            await session.execute(delete(Customer).where(Customer.id == c["id"]))
            customer = Customer(
                id=c["id"],
                full_name=c["full_name"],
                date_of_birth=c["date_of_birth"],
                nationality=c["nationality"],
                id_type=c["id_type"],
                id_number=c["id_number"],
                email=c["email"],
                phone=c["phone"],
                address=c["address"],
                employment_status=c["employment_status"],
                employer=c.get("employer"),
                annual_income=c["annual_income"],
                credit_score=c.get("credit_score", 0),
                pep_flag=c.get("pep_flag", False),
                sanctions_flag=c.get("sanctions_flag", False),
                aml_risk_score=c.get("aml_risk_score", 0.0),
                risk_profile=c.get("risk_profile", "STANDARD"),
                transaction_profile=c.get("transaction_profile"),
                notes=c.get("notes"),
                kyc_status="PENDING",
            )
            session.add(customer)
            flag = "[PEP]" if c.get("pep_flag") else ""
            print(f"  [load] {c['full_name']} ({c['risk_profile']}) {flag}")

        await session.commit()
        print(f"[OK] {len(customers_data)} customers loaded")

        # ── Policies ─────────────────────────────────────────────────────────
        print("\nLoading policies into database...")
        from app.models.policy import PolicyVersion
        from sqlalchemy import update

        policy_keys = ["lending_policy", "kyc_policy", "aml_policy", "sanctions_policy"]
        for key in policy_keys:
            # Deactivate existing active versions so reload creates a fresh one
            await session.execute(
                update(PolicyVersion)
                .where(PolicyVersion.policy_key == key)
                .where(PolicyVersion.is_active == True)
                .values(is_active=False)
            )
            # Clear cache so fresh YAML is compiled
            policy_engine._policy_cache.pop(key, None)
            policy_engine._prompt_cache.pop(key, None)
            policy_engine._version_cache.pop(key, None)

            try:
                version_id = await policy_engine.ensure_policy_versioned(key, session)
                policy = policy_engine.get_policy(key)
                print(f"  [load] {key}: {policy.get('name')} v{policy.get('version')}")
            except Exception as e:
                print(f"  [FAIL] {key}: {e}")

        await session.commit()
        print(f"[OK] {len(policy_keys)} policies loaded")

    print("\n" + "="*60)
    print("[OK] Seed complete!")
    print("="*60)
    print("\nIMPORTANT: Set your Anthropic API key in .env:")
    print("  ANTHROPIC_API_KEY=sk-ant-...")
    print("\nStart the server:")
    print("  py -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000")
    print("\nOpen: http://localhost:8000")


if __name__ == "__main__":
    asyncio.run(seed())
