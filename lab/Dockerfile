# syntax=docker/dockerfile:1
FROM python:3.12-slim AS build
WORKDIR /app
ENV POETRY_VIRTUALENVS_IN_PROJECT=true POETRY_NO_INTERACTION=1
RUN pip install --no-cache-dir poetry==2.2.1
COPY pyproject.toml poetry.lock ./
RUN poetry sync --only lab --no-root
COPY src/engine/ src/engine/
COPY release/core-files.txt release/build_wheel.py release/stage_core.py release/
RUN python -m release.build_wheel && .venv/bin/python -m pip install --no-index --no-deps dist/*.whl

FROM build AS dev
RUN poetry sync --only lab,dev --no-root && .venv/bin/python -m pip install --no-build-isolation --no-deps --no-index -e .
COPY examples/ examples/
COPY portable/verify.mjs portable/verify.mjs
COPY tests/__init__.py tests/
COPY tests/engine/ tests/engine/
COPY run.py ./
COPY lab/ lab/
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
CMD ["python", "-m", "unittest", "discover", "-s", "tests/engine"]

FROM python:3.12-slim AS lab
WORKDIR /app
ENV VIRTUAL_ENV=/app/.venv PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY --from=build /app/.venv .venv/
COPY --chmod=u=rwX,go=rX examples/ examples/
COPY --chmod=u=rwX,go=rX lab/ lab/
RUN mkdir /history && chown 10001:10001 /history
ENV VITRYC_DB=/history/argus.sqlite3
USER 10001:10001
EXPOSE 8765
ENTRYPOINT ["python","-m","lab"]
CMD ["serve", "--container"]
