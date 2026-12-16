# Deployment

The FastAPI backend can be deployed on Vercel. The Streamlit interface requires
a persistent Python process and must be hosted separately, for example on
[Streamlit Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy).
Vercel uses the FastAPI entry point configured in `pyproject.toml`.

## Backend on Vercel

1. Provision a Redis instance supporting RedisJSON and RediSearch, such as
   Redis Stack or a compatible Redis 8 service. The service must be reachable
   from Vercel and its URL should use TLS when available.
2. Import this repository as a Vercel project and select the FastAPI framework
   if prompted. Set these environment variables in the Vercel project:
   - `OPENAI_API_KEY`: your provider key.
   - `MODEL_NAME`: a model your account supports, e.g. `openai:gpt-4o-mini`.
   - `REDIS_URL`: the private connection URL for the Redis instance.
   - `BACKEND_API_KEY`: a long, randomly generated secret shared only with the
     Streamlit server. For example, generate one locally with
     `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
3. Deploy and record the HTTPS deployment address. The backend requires the
   shared key on all routes and refuses Vercel requests if authentication or
   Redis is not configured. Sessions and Redis checkpoints expire after
   24 hours of inactivity. A shared request limit reduces abuse, but is not
   a substitute for individual user authentication or per-user quotas.

## Streamlit UI

1. Deploy `streamlit_app.py` on a host that runs Streamlit.
2. Set `BACKEND_URL` to the backend's HTTPS address and `BACKEND_API_KEY` to the
   same secret configured on Vercel, using the Streamlit host's secrets manager.
   Keep `OPENAI_API_KEY` and `REDIS_URL` only on the backend.
3. Open the UI, ask a question, create a study plan, and verify that a new
   conversation starts with fresh memory.

Never commit real keys or Redis credentials. The guardrails reduce some common
instruction-injection attempts but cannot guarantee detection of every unsafe
or indirect request. The Vercel/Redis deployment requires a real external Redis
service and has not been verified against one in this workspace.
