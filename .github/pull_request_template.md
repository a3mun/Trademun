## Summary
<!-- Describe the user-visible or operational change. -->

## Change scope
- [ ] Backend
- [ ] Frontend
- [ ] Database / schema
- [ ] Deployment / infrastructure
- [ ] Documentation only

## Validation
- [ ] Backend tests run; result recorded below.
- [ ] Frontend production build run when frontend files changed.
- [ ] Relevant CI workflows pass for the exact PR head commit.
- [ ] Desktop and mobile behavior reviewed when UI changed.
- [ ] API contracts, authorization, rate limits, and error paths reviewed when relevant.

**Backend test result:**  
**Frontend build result:**  
**CI commit SHA:**

## Data and security safety
- [ ] Reviewed `api/models.py` and `api/database.py` diffs.
- [ ] No unintended migration, destructive SQL, or production data reset.
- [ ] No secrets, `.env`, backups, runtime files, or local artifacts included.
- [ ] Authentication, authorization, and rate-limit behavior reviewed where relevant.

## Release readiness
- [ ] Deployment branch and exact target commit are explicitly identified.
- [ ] Current API and Scheduler image IDs were checked and confirmed equal before deployment.
- [ ] Backend changes will update `api` and `scheduler` together.
- [ ] API and Scheduler image IDs will be compared after deployment.
- [ ] Required backup and rollback plan are documented for schema changes.
- [ ] Production deployment has **not** been performed unless explicitly authorized.
- [ ] Post-deploy health checks and browser smoke tests are planned.

## Notes, risks, and follow-up
<!-- List known limitations, skipped tests, migration notes, and manual steps. -->
