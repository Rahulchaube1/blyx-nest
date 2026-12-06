package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
)

const projectLock = "Blyx.lock"

type lockfile struct {
	Format   int   `json:"format"`
	Packages []pin `json:"packages"`
}

func (p pin) valid() bool {
	return idPattern.MatchString(p.Slug) && filepath.IsLocal(p.Slug) && verPattern.MatchString(p.Version) && hashPattern.MatchString(p.SHA256)
}

// Before the first single-file lock, import the previous per-package pins.
func loadPins() (map[string]pin, bool, error) {
	pins := make(map[string]pin)
	info, err := os.Lstat(projectLock)
	if err == nil {
		if !info.Mode().IsRegular() || info.Size() > 4<<20 {
			return nil, false, errors.New("invalid Blyx.lock file")
		}
		data, err := os.ReadFile(projectLock)
		if err != nil {
			return nil, false, err
		}
		var doc lockfile
		if err = json.Unmarshal(data, &doc); err != nil {
			return nil, false, err
		}
		if doc.Format != 1 || doc.Packages == nil {
			return nil, false, errors.New("unsupported Blyx.lock format")
		}
		for _, p := range doc.Packages {
			if _, seen := pins[p.Slug]; seen || !p.valid() {
				return nil, false, errors.New("invalid or duplicate package in Blyx.lock")
			}
			pins[p.Slug] = p
		}
		return pins, true, nil
	}
	if !os.IsNotExist(err) {
		return nil, false, err
	}
	info, err = os.Lstat("nest.lock")
	if os.IsNotExist(err) {
		return pins, false, nil
	}
	if err != nil {
		return nil, false, err
	}
	if !info.IsDir() {
		return nil, false, errors.New("nest.lock must be a directory")
	}
	entries, err := os.ReadDir("nest.lock")
	if err != nil {
		return nil, false, err
	}
	for _, entry := range entries {
		if strings.HasSuffix(entry.Name(), ".json") {
			p, err := readPin(filepath.Join("nest.lock", entry.Name()))
			if err != nil {
				return nil, false, err
			}
			pins[p.Slug] = p
		}
	}
	return pins, false, nil
}

func orderedPins(pins map[string]pin) []pin {
	ordered := make([]pin, 0, len(pins))
	for _, p := range pins {
		ordered = append(ordered, p)
	}
	sort.Slice(ordered, func(i, j int) bool { return ordered[i].Slug < ordered[j].Slug })
	return ordered
}

func writeLock(pins map[string]pin) error {
	file, err := os.CreateTemp(".", ".nest-pins-")
	if err != nil {
		return err
	}
	defer os.Remove(file.Name())
	encoder := json.NewEncoder(file)
	encoder.SetIndent("", "  ")
	err = encoder.Encode(lockfile{1, orderedPins(pins)})
	if err == nil {
		err = file.Sync()
	}
	closeErr := file.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	return os.Rename(file.Name(), projectLock)
}

// The guard file holds no state. Closing the descriptor releases the OS lock,
// including after a crash, without replacing the inode under another writer.
func withProjectLock(fn func(map[string]pin, bool) error) error {
	if err := directory(".nest"); err != nil {
		return err
	}
	file, err := os.OpenFile(filepath.Join(".nest", "guard"), os.O_CREATE|os.O_RDWR, 0600)
	if err != nil {
		return err
	}
	defer file.Close()
	if err := lockDescriptor(file); err != nil {
		return fmt.Errorf("lock project: %w", err)
	}
	pins, exists, err := loadPins()
	if err != nil {
		return err
	}
	return fn(pins, exists)
}
