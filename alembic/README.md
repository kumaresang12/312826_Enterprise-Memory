# Database Migrations with Alembic

This directory contains database migration scripts managed by Alembic for the Enterprise Memory application.

## 📁 Structure

```
alembic/
├── versions/           # Migration scripts (auto-generated)
├── env.py             # Alembic environment configuration
├── script.py.mako     # Template for new migration files
└── README.md          # This file
```

## 🚀 Common Commands

### For Developers (Local Development)

**Generate a new migration after changing SQLAlchemy models:**
```bash
alembic revision --autogenerate -m "Description of changes"
```

**Apply all pending migrations:**
```bash
alembic upgrade head
```

**Rollback the last migration:**
```bash
alembic downgrade -1
```

**View migration history:**
```bash
alembic history
```

**Check current database version:**
```bash
alembic current
```

**View pending migrations:**
```bash
alembic heads
```

### For Docker/Production

**Run migrations in Docker container:**
```bash
docker exec -it <container-name> alembic upgrade head
```

**Kubernetes init container** (auto-runs before app starts):
```yaml
initContainers:
- name: run-migrations
  image: your-image:tag
  command: ["alembic", "upgrade", "head"]
  env:
    - name: DATABASE_URL
      valueFrom:
        secretKeyRef:
          name: db-secret
          key: connection-string
```

## 📝 Workflow Example

### Scenario: Adding a new column to `em_tenant_configs`

**Step 1: Update your SQLAlchemy model**
```python
# src/reinvention_ai_enterprise_memory/config/database.py

class TenantConfigTable(Base):
    __tablename__ = "em_tenant_configs"
    
    tenant_id = Column(String, primary_key=True)
    tenant_name = Column(String, nullable=False)
    email = Column(String, nullable=True)  # ← NEW COLUMN
```

**Step 2: Generate migration**
```bash
alembic revision --autogenerate -m "Add email column to tenant config"
```

This creates: `alembic/versions/abc123_add_email_column_to_tenant_config.py`

**Step 3: Review the generated migration**
```python
def upgrade() -> None:
    op.add_column('em_tenant_configs', 
        sa.Column('email', sa.String(), nullable=True))

def downgrade() -> None:
    op.drop_column('em_tenant_configs', 'email')
```

**Step 4: Apply the migration locally**
```bash
alembic upgrade head
```

**Step 5: Commit to Git**
```bash
git add alembic/versions/abc123_add_email_column_to_tenant_config.py
git commit -m "feat: Add email column to tenant config"
git push
```

**Step 6: Deploy** (migrations run automatically via Docker/K8s)

## ⚠️ Important Notes

### DO:
- ✅ **Always review** auto-generated migrations before applying
- ✅ **Test migrations** on a dev database first
- ✅ **Commit migration files** to Git
- ✅ **Run migrations** before deploying new code
- ✅ **Write reversible** downgrade functions when possible

### DON'T:
- ❌ **Never edit** applied migrations (create a new one instead)
- ❌ **Don't skip migrations** (apply them in order)
- ❌ **Don't delete** migration files from Git
- ❌ **Don't run** `create_all()` in production (use migrations)
- ❌ **Don't modify** database schema manually (use migrations)

## 🔍 Understanding Migration Files

Each migration file has two functions:

```python
def upgrade() -> None:
    """
    This runs when applying the migration (moving forward).
    Example: Creating tables, adding columns, creating indexes.
    """
    op.create_table('users',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(50), nullable=False)
    )

def downgrade() -> None:
    """
    This runs when reverting the migration (moving backward).
    Should undo everything in upgrade().
    """
    op.drop_table('users')
```

## 🐛 Troubleshooting

**Problem: "Can't locate revision identified by 'abc123'"**
- **Solution:** Ensure all migration files are present and DATABASE_URL is correct

**Problem: "Target database is not up to date"**
- **Solution:** Run `alembic upgrade head` to apply pending migrations

**Problem: Migration fails halfway**
- **Solution:** Check database state, fix the issue, then run `alembic upgrade head` again

**Problem: Need to undo a bad migration**
- **Solution:** Run `alembic downgrade -1` to rollback the last migration

## 📚 Additional Resources

- [Alembic Documentation](https://alembic.sqlalchemy.org/)
- [SQLAlchemy Documentation](https://docs.sqlalchemy.org/)
- [Enterprise Memory Migration Guide](../docs/database-migrations.md)

## 🔐 Security Notes

- **Never commit** DATABASE_URL credentials to Git
- **Use environment variables** for database connection strings
- **Restrict database access** to migration service accounts
- **Audit migration logs** in production environments
