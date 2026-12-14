package main

import (
	"encoding/json"
	"testing"
	"time"
)

func TestLeaseAndWork(t *testing.T) {
	now := time.Now()
	for _, k := range []int{0, 3, maxIterations + 1, -1} {
		s := setting{Token: "test", K: k, Until: now.Add(time.Second).UnixNano()}
		raw, err := json.Marshal(s)
		if err != nil {
			t.Fatal(err)
		}
		got, expiry, err := validSetting(raw, now)
		if k < 0 || k > maxIterations {
			if err == nil {
				t.Fatalf("out-of-range K %d accepted", k)
			}
			continue
		}
		if err != nil || got != s {
			t.Fatalf("valid setting rejected: %v, %v", got, err)
		}
		active := &activeSetting{setting: got, deadline: expiry}
		activeWork.Store(active)
		adaptiveCheckoutWork()
		if active.ops.Load() != uint64(k) || active.calls.Load() != 1 {
			t.Fatalf("incorrect invocation accounting for K=%d", k)
		}
		activeWork.Store(&activeSetting{setting: got, deadline: time.Now().Add(-1)})
		adaptiveCheckoutWork()
		if activeWork.Load().ops.Load() != 0 {
			t.Fatal("expired lease performed injected work")
		}
	}
	activeWork.Store(nil)
}

func BenchmarkFixedSHA256(b *testing.B) {
	for i := 0; i < b.N; i++ {
		consumedDigest.Add(runHashes(1))
	}
}
