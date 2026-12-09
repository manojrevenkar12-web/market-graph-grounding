package main

import (
	"encoding/json"
	"flag"
	"log"
	"net/http"
	"strconv"
	"time"
)

func writeJSON(w http.ResponseWriter, code int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(code)
	_ = json.NewEncoder(w).Encode(v)
}

// Handler exposes the graph over HTTP.
func Handler(g *Graph) http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, _ *http.Request) {
		writeJSON(w, 200, map[string]any{"ok": true, "as_of_day": g.Snap.AsOfDay, "edges": len(g.Snap.Edges)})
	})
	mux.HandleFunc("GET /v1/companies/{ref}/links", func(w http.ResponseWriter, r *http.Request) {
		id, ok := g.ID(r.PathValue("ref"))
		if !ok {
			writeJSON(w, 404, map[string]string{"error": "unknown company"})
			return
		}
		writeJSON(w, 200, map[string]any{"company": id, "as_of_day": g.Snap.AsOfDay, "links": g.Links(id)})
	})
	mux.HandleFunc("GET /v1/companies/{ref}/exposure", func(w http.ResponseWriter, r *http.Request) {
		id, ok := g.ID(r.PathValue("ref"))
		if !ok {
			writeJSON(w, 404, map[string]string{"error": "unknown company"})
			return
		}
		writeJSON(w, 200, map[string]any{"company": id, "exposed": g.Exposure(id)})
	})
	mux.HandleFunc("GET /v1/paths", func(w http.ResponseWriter, r *http.Request) {
		a, okA := g.ID(r.URL.Query().Get("from"))
		b, okB := g.ID(r.URL.Query().Get("to"))
		if !okA || !okB {
			writeJSON(w, 400, map[string]string{"error": "from and to must be known tickers or ids"})
			return
		}
		hops, err := strconv.Atoi(r.URL.Query().Get("max_hops"))
		if err != nil || hops < 1 || hops > 6 {
			hops = 3
		}
		writeJSON(w, 200, map[string]any{"from": a, "to": b, "path": g.Path(a, b, hops)})
	})
	return mux
}

func main() {
	snap := flag.String("snapshot", "testdata/snapshot.json", "graph snapshot written by `mgg export`")
	addr := flag.String("addr", ":8080", "listen address")
	flag.Parse()
	g, err := Load(*snap)
	if err != nil {
		log.Fatal(err)
	}
	srv := &http.Server{Addr: *addr, Handler: Handler(g), ReadHeaderTimeout: 5 * time.Second}
	log.Printf("graphd: %d edges as of day %d on %s", len(g.Snap.Edges), g.Snap.AsOfDay, *addr)
	log.Fatal(srv.ListenAndServe())
}
