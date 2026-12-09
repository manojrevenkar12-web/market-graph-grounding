// Package main serves the verified knowledge graph to the product's Go backend: company links with their source
// sentences, the companies most exposed to an earnings event, and supply-chain paths between two companies.
package main

import (
	"encoding/json"
	"fmt"
	"os"
	"sort"
)

// Source is a sentence an edge was built from.
type Source struct {
	Day  int    `json:"day"`
	Doc  string `json:"doc"`
	Text string `json:"text"`
}

// Edge is one verified relationship, live on the snapshot day.
type Edge struct {
	Rel     string   `json:"rel"`
	Src     string   `json:"src"`
	Dst     string   `json:"dst"`
	Share   *float64 `json:"share"`
	Score   float64  `json:"score"`
	Status  string   `json:"status"`
	Sources []Source `json:"sources"`
}

// Company is the minimal reference data the API returns with ids.
type Company struct {
	Ticker string `json:"ticker"`
	Name   string `json:"name"`
	Sector string `json:"sector"`
}

// Snapshot is the graph as of one day, as exported by `mgg export`.
type Snapshot struct {
	AsOfDay   int                `json:"as_of_day"`
	Companies map[string]Company `json:"companies"`
	Edges     []Edge             `json:"edges"`
}

// Graph indexes a snapshot for the queries the API serves.
type Graph struct {
	Snap      Snapshot
	byTicker  map[string]string
	supplyIn  map[string][]Edge // dst -> edges (its suppliers)
	supplyOut map[string][]Edge // src -> edges (its customers)
	competes  map[string][]string
}

// Load reads and indexes a snapshot file.
func Load(path string) (*Graph, error) {
	raw, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	var s Snapshot
	if err := json.Unmarshal(raw, &s); err != nil {
		return nil, fmt.Errorf("snapshot %s: %w", path, err)
	}
	return New(s), nil
}

// New indexes an in-memory snapshot.
func New(s Snapshot) *Graph {
	g := &Graph{Snap: s, byTicker: map[string]string{}, supplyIn: map[string][]Edge{}, supplyOut: map[string][]Edge{}, competes: map[string][]string{}}
	for id, c := range s.Companies {
		g.byTicker[c.Ticker] = id
	}
	seen := map[string]map[string]bool{}
	add := func(a, b string) {
		if seen[a] == nil {
			seen[a] = map[string]bool{}
		}
		if !seen[a][b] {
			seen[a][b] = true
			g.competes[a] = append(g.competes[a], b)
		}
	}
	for _, e := range s.Edges {
		switch e.Rel {
		case "supplies":
			g.supplyIn[e.Dst] = append(g.supplyIn[e.Dst], e)
			g.supplyOut[e.Src] = append(g.supplyOut[e.Src], e)
		case "competes":
			add(e.Src, e.Dst)
			add(e.Dst, e.Src)
		}
	}
	for k := range g.competes {
		sort.Strings(g.competes[k])
	}
	return g
}

// ID resolves a ticker or an id.
func (g *Graph) ID(tickerOrID string) (string, bool) {
	if _, ok := g.Snap.Companies[tickerOrID]; ok {
		return tickerOrID, true
	}
	id, ok := g.byTicker[tickerOrID]
	return id, ok
}

// ExposureItem is one company exposed to another's results.
type ExposureItem struct {
	Kind    string   `json:"kind"`
	Company string   `json:"company"`
	Share   *float64 `json:"share"`
}

const material = 0.10

// Exposure lists the suppliers whose stated share of revenue from the company is material (or unstated), largest
// first, then up to two competitors. It must match the Python preview pack exactly (see the parity test).
func (g *Graph) Exposure(id string) []ExposureItem {
	sup := []Edge{}
	for _, e := range g.supplyIn[id] {
		if e.Share == nil || *e.Share >= material {
			sup = append(sup, e)
		}
	}
	sort.SliceStable(sup, func(i, j int) bool {
		a, b := sup[i], sup[j]
		if (a.Share == nil) != (b.Share == nil) {
			return a.Share != nil
		}
		if a.Share != nil && *a.Share != *b.Share {
			return *a.Share > *b.Share
		}
		return a.Src < b.Src
	})
	out := []ExposureItem{}
	for i, e := range sup {
		if i == 8 {
			break
		}
		out = append(out, ExposureItem{"supp", e.Src, e.Share})
	}
	for i, c := range g.competes[id] {
		if i == 2 {
			break
		}
		out = append(out, ExposureItem{"comp", c, nil})
	}
	return out
}

// Path finds the shortest directed supply chain from a to b (a sells to x, x sells to ... b), up to maxHops edges.
func (g *Graph) Path(a, b string, maxHops int) []string {
	if a == b {
		return []string{a}
	}
	prev := map[string]string{a: ""}
	frontier := []string{a}
	for hop := 0; hop < maxHops && len(frontier) > 0; hop++ {
		next := []string{}
		for _, n := range frontier {
			outs := g.supplyOut[n]
			sort.Slice(outs, func(i, j int) bool { return outs[i].Dst < outs[j].Dst })
			for _, e := range outs {
				if _, seen := prev[e.Dst]; seen {
					continue
				}
				prev[e.Dst] = n
				if e.Dst == b {
					path := []string{b}
					for cur := n; cur != ""; cur = prev[cur] {
						path = append([]string{cur}, path...)
					}
					return path
				}
				next = append(next, e.Dst)
			}
		}
		frontier = next
	}
	return nil
}

// Links returns a company's suppliers, customers and competitors with sources.
func (g *Graph) Links(id string) map[string]any {
	return map[string]any{"suppliers": g.supplyIn[id], "customers": g.supplyOut[id], "competitors": g.competes[id]}
}
