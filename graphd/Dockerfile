FROM golang:1.22 AS build
WORKDIR /src
COPY . .
RUN CGO_ENABLED=0 go build -o /graphd .

FROM gcr.io/distroless/static
COPY --from=build /graphd /graphd
COPY testdata/snapshot.json /data/snapshot.json
EXPOSE 8080
ENTRYPOINT ["/graphd", "-snapshot", "/data/snapshot.json"]
