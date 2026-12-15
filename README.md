# ShopNest gateway in Docker (Class 29)

The gateway of the last class, with three new files:

- `.dockerignore`: files that never go into the build, like `.env` and `class29.env`.
- `class29.env`: the settings we give to the container when it starts.
- `Dockerfile.finished`: the finished Dockerfile. If you fall behind in class, run `cp Dockerfile.finished Dockerfile`.

Run every command from inside this folder. Start the user service of the last class on port 8001 first.

```bash
docker build -t shopnest-gateway:v1 .
docker run -d --name class29-gateway --env-file class29.env -p 127.0.0.1:18080:8080 shopnest-gateway:v1
curl -s http://127.0.0.1:18080/gateway/pools; echo
```

If the `users` list is empty, read Part 7 of the class: inside a container `localhost` is the container itself, so `class29.env` must say `USERS_COPIES=http://host.docker.internal:8001`.

## Try it yourself: the catalog, with search by meaning, in Compose

The folder `catalog/` is the catalog of the last class, the service that searches products by meaning with Gemini embeddings and cosine. It has its own `Dockerfile`. The file `compose.yaml` starts four containers with one command: MySQL, Redis, the catalog and the gateway. The user service stays on the laptop, on port 8001.

`compose.yaml` has **six blanks** (`___`), each with a hint above it. Fill them in first. The answer is `compose.finished.yaml`.

```bash
cp Dockerfile.finished Dockerfile                  # only if you have no Dockerfile of your own from the class
read -rs MYSQL_PASSWORD && export MYSQL_PASSWORD     # any new password: it is only for this MySQL in a container
docker compose up -d --build                         # about half a minute the first time
docker compose run --rm catalog /venv/bin/python -m scripts.load_products   # 194 products, only once
curl -s "http://127.0.0.1:18080/api/v1/products/search?query=lipstick&size=2"; echo
```

- Wait a few seconds after `up`: the gateway asks the catalog for `/health` every 2 seconds before it sends requests to it.
- Inside Compose, every service finds the others by name: the catalog reaches MySQL at `mysql:3306`, and the gateway reaches the catalog at `catalog:8000`.
- The products stay after `docker compose down` and `up` again, because MySQL keeps them in the volume `mysql-data`. `docker compose down -v` deletes them too.
- The catalog prints a Kafka warning every second. That is fine: we did not start Kafka here, and orders are not part of this try.

**Search by meaning** needs your free Gemini key and the numbers of all products. The key is never written in a file:

```bash
read -rs GEMINI_API_KEY && export GEMINI_API_KEY
docker compose up -d                                 # the catalog now gets the key from your terminal
docker compose run --rm catalog /venv/bin/python -m scripts.embed_products   # about 70 seconds, once
curl -s "http://127.0.0.1:18080/api/v1/products/search/meaning?query=something%20for%20my%20lips"; echo
```

Without the key, the meaning search gives back `[]`, and the plain search above still works.

To stop and remove everything: `docker compose down -v`.
