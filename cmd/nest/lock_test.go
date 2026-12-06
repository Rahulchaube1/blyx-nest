package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
)

func TestProjectLockMigrationAndConcurrentWriters(t *testing.T) {
	t.Chdir(t.TempDir())
	old := pin{"old", "0.1.0", strings.Repeat("a", 64)}
	if err := os.Mkdir("nest.lock", 0755); err != nil {
		t.Fatal(err)
	}
	data, _ := json.Marshal(old)
	if err := os.WriteFile(filepath.Join("nest.lock", "old.json"), data, 0644); err != nil {
		t.Fatal(err)
	}
	var wg sync.WaitGroup
	for _, name := range []string{"newa", "newb"} {
		wg.Add(1)
		go func(slug string) {
			defer wg.Done()
			if err := withProjectLock(func(pins map[string]pin, exists bool) error {
				pins[slug] = pin{slug, "1.2.3", strings.Repeat("b", 64)}
				return writeLock(pins)
			}); err != nil {
				t.Error(err)
			}
		}(name)
	}
	wg.Wait()
	pins, exists, err := loadPins()
	if err != nil || !exists || len(pins) != 3 || pins["old"] != old {
		t.Fatalf("pins=%v exists=%t err=%v", pins, exists, err)
	}
}

func TestProjectLockRejectsRepeatedPins(t *testing.T) {
	t.Chdir(t.TempDir())
	p := pin{"sample", "0.1.0", strings.Repeat("f", 64)}
	data, _ := json.Marshal(lockfile{1, []pin{p, p}})
	if err := os.WriteFile(projectLock, data, 0644); err != nil {
		t.Fatal(err)
	}
	if _, _, err := loadPins(); err == nil {
		t.Fatal("accepted duplicate pin")
	}
}
