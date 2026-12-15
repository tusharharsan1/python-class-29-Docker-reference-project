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
