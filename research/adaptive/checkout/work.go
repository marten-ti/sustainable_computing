// Benchmark-only instrumentation for Online Boutique's checkout service.
// The control and status paths are private, local mounts on the benchmark node.
package main

import (
	"crypto/sha256"
	"encoding/json"
	"errors"
	"os"
	"sync/atomic"
	"time"
)

const (
	maxIterations = 4096
	controlFile   = "/adaptive-control/setting.json"
	statusFile    = "/adaptive-status/status.json"
	maxLease      = 8 * time.Minute
)

type setting struct {
	Token string `json:"token"`
	K     int    `json:"k"`
	Until int64  `json:"expires_ns"`
}

type activeSetting struct {
	setting
	deadline time.Time
	calls    atomic.Uint64
	ops      atomic.Uint64
}

var activeWork atomic.Pointer[activeSetting]
var consumedDigest atomic.Uint64
var fixedWorkBuffer = func() (buf [4096]byte) {
	for i := range buf {
		buf[i] = byte(i*113 + i/31)
	}
	return buf
}()

func validSetting(raw []byte, now time.Time) (setting, time.Time, error) {
	var next setting
	if err := json.Unmarshal(raw, &next); err != nil {
		return next, time.Time{}, err
	}
	if next.Token == "" || next.K < 0 || next.K > maxIterations {
		return next, time.Time{}, errors.New("invalid benchmark setting")
	}
	ttl := time.Unix(0, next.Until).Sub(now)
	if ttl <= 0 || ttl > maxLease {
		return next, time.Time{}, errors.New("invalid benchmark lease")
	}
	return next, now.Add(ttl), nil
}

func startAdaptiveWatcher() {
	go func() {
		ticks := time.NewTicker(250 * time.Millisecond)
		defer ticks.Stop()
		lastPublished := time.Time{}
		for now := range ticks.C {
			current := activeWork.Load()
			changed := false
			data, err := os.ReadFile(controlFile)
			if err == nil {
				next, expires, err := validSetting(data, now)
				if err == nil && (current == nil || next.Token != current.Token) {
					current = &activeSetting{setting: next, deadline: expires}
					activeWork.Store(current)
					changed = true
				}
			}
			if !changed && now.Sub(lastPublished) < time.Second {
				continue
			}
			if current != nil {
				status := struct {
					setting
					Expired   bool   `json:"expired"`
					Calls     uint64 `json:"calls"`
					Ops       uint64 `json:"ops"`
					Digest    uint64 `json:"digest"`
					SampledNS int64  `json:"sampled_ns"`
					PID       int    `json:"pid"`
				}{current.setting, !time.Now().Before(current.deadline),
					current.calls.Load(), current.ops.Load(), consumedDigest.Load(), time.Now().UnixNano(), os.Getpid()}
				body, err := json.Marshal(status)
				if err == nil && os.WriteFile(statusFile+".tmp", body, 0644) == nil {
					_ = os.Rename(statusFile+".tmp", statusFile)
				}
			}
			lastPublished = now
		}
	}()
}

func runHashes(n int) uint64 {
	var result uint64
	for i := 0; i < n; i++ {
		sum := sha256.Sum256(fixedWorkBuffer[:])
		result += uint64(sum[i%len(sum)])
	}
	return result
}

func adaptiveCheckoutWork() {
	current := activeWork.Load()
	k := 0
	if current != nil && time.Now().Before(current.deadline) {
		k = current.K
	}
	consumedDigest.Add(runHashes(k) + 1)
	if current != nil {
		current.ops.Add(uint64(k))
		current.calls.Add(1)
	}
}
