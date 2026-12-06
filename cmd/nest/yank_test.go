package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"testing"
)

func TestOnlyExistingLocksCanRestoreYankedRelease(t *testing.T) {
	t.Chdir(t.TempDir())
	blob, v := fixture(t)
	yanked := v
	yanked.Yanked = "incorrect result"
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/files/sample/1.0.0.zip" {
			_, _ = w.Write(blob)
			return
		}
		if r.URL.Path != "/api/v1/packages/sample.json" {
			http.NotFound(w, r)
			return
		}
		_ = json.NewEncoder(w).Encode(map[string]any{"slug": "sample", "kind": "library", "module": "sample", "latest": "", "versions": []release{yanked}})
	}))
	defer server.Close()
	t.Setenv("BLYX_NEST_URL", server.URL)
	if err := run([]string{"add", "sample@1.0.0"}); err == nil {
		t.Fatal("new project installed a yanked version")
	}
	if err := run([]string{"add", "sample"}); err == nil {
		t.Fatal("new project resolved a yanked version")
	}
	old := pin{"sample", v.Version, v.SHA256}
	if err := writeLock(map[string]pin{"sample": old}); err != nil {
		t.Fatal(err)
	}
	if err := run([]string{"install"}); err != nil {
		t.Fatal(err)
	}
	if _, err := os.Stat("vendor/sample/sample.blyx"); err != nil {
		t.Fatal(err)
	}
}
