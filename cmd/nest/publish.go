package main

import (
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
)

func requestPublication(args []string) error {
	exe, err := os.Executable()
	if err != nil {
		return err
	}
	exe, err = filepath.EvalSymlinks(exe)
	if err != nil {
		return err
	}
	script := filepath.Join(filepath.Dir(exe), "libexec", "nest", "publish.py")
	if _, err := os.Stat(script); err != nil {
		return errors.New("publisher files missing; extract the complete Nest release archive")
	}
	names := []string{"python3", "python"}
	if runtime.GOOS == "windows" {
		names = []string{"py", "python", "python3"}
	}
	for _, name := range names {
		path, err := exec.LookPath(name)
		if err != nil {
			continue
		}
		params := []string{"-I", "-B", script}
		if name == "py" {
			params = append([]string{"-3"}, params...)
		}
		cmd := exec.Command(path, append(params, args...)...)
		cmd.Stdin, cmd.Stdout, cmd.Stderr = os.Stdin, os.Stdout, os.Stderr
		return cmd.Run()
	}
	return errors.New("publishing requires Python 3.11 or newer and Git")
}
