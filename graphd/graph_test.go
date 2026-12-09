package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"testing"
)

func load(t *testing.T) *Graph {
	t.Helper()
	g, err := Load("testdata/snapshot.json")
	if err != nil {
		t.Fatal(err)
	}
	return g
}

// The Go service and the Python study must list exactly the same exposed companies for every company.
func TestExposureMatchesPython(t *testing.T) {
	g := load(t)
	raw, err := os.ReadFile("testdata/expected_exposure.json")
	if err != nil {
		t.Fatal(err)
	}
	var want map[string][]ExposureItem
	if err := json.Unmarshal(raw, &want); err != nil {
		t.Fatal(err)
	}
	if len(want) == 0 {
		t.Fatal("no expectations")
	}
	for id, exp := range want {
		got := g.Exposure(id)
		if len(got) != len(exp) {
			t.Fatalf("%s: got %d items, want %d", id, len(got), len(exp))
		}
		for i := range exp {
			if got[i].Kind != exp[i].Kind || got[i].Company != exp[i].Company {
				t.Fatalf("%s item %d: got %+v, want %+v", id, i, got[i], exp[i])
			}
		}
	}
}

func share(x float64) *float64 { return &x }

func TestPathAndExposureOrdering(t *testing.T) {
	g := New(Snapshot{
		Companies: map[string]Company{"A": {Ticker: "AAA"}, "B": {Ticker: "BBB"}, "C": {Ticker: "CCC"}, "D": {Ticker: "DDD"}},
		Edges: []Edge{
			{Rel: "supplies", Src: "A", Dst: "B", Share: share(0.2)},
			{Rel: "supplies", Src: "B", Dst: "C", Share: share(0.3)},
			{Rel: "supplies", Src: "D", Dst: "C", Share: nil},
			{Rel: "supplies", Src: "A", Dst: "C", Share: share(0.05)},
			{Rel: "competes", Src: "C", Dst: "A"},
		},
	})
	if p := g.Path("A", "C", 3); len(p) != 2 || p[1] != "C" {
		t.Fatalf("shortest path should be the direct edge, got %v", p)
	}
	if p := g.Path("C", "A", 3); p != nil {
		t.Fatalf("supply paths are directed, got %v", p)
	}
	ex := g.Exposure("C")
	if len(ex) != 3 || ex[0].Company != "B" || ex[1].Company != "D" || ex[2].Kind != "comp" {
		t.Fatalf("stated shares first, immaterial dropped, then rivals: %+v", ex)
	}
}

func TestHTTP(t *testing.T) {
	g := load(t)
	srv := httptest.NewServer(Handler(g))
	defer srv.Close()
	var anyTicker string
	for _, c := range g.Snap.Companies {
		anyTicker = c.Ticker
		break
	}
	for _, tc := range []struct {
		path string
		code int
	}{{"/healthz", 200}, {"/v1/companies/" + anyTicker + "/links", 200}, {"/v1/companies/" + anyTicker + "/exposure", 200},
		{"/v1/companies/NOPE/links", 404}, {"/v1/paths?from=NOPE&to=" + anyTicker, 400}} {
		res, err := http.Get(srv.URL + tc.path)
		if err != nil {
			t.Fatal(err)
		}
		if res.StatusCode != tc.code {
			t.Fatalf("%s: status %d, want %d", tc.path, res.StatusCode, tc.code)
		}
		res.Body.Close()
	}
}
