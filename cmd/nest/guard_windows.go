//go:build windows

package main

import (
	"os"
	"syscall"
	"unsafe"
)

var lockFileEx = syscall.NewLazyDLL("kernel32.dll").NewProc("LockFileEx")

func lockDescriptor(file *os.File) error {
	var overlap syscall.Overlapped
	const exclusive = 2
	ok, _, err := lockFileEx.Call(file.Fd(), exclusive, 0, 1, 0, uintptr(unsafe.Pointer(&overlap)))
	if ok == 0 {
		return err
	}
	return nil
}
