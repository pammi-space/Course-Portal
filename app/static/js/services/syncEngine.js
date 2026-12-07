function createSyncEngine({ store, deviceId, apiBaseUrl }) {
    let debounceTimer = null;

    async function fetchServerBootstrap() {
        const res = await fetch(`${apiBaseUrl}/bootstrap`, {
            headers: { "X-Device-ID": deviceId }
        });
        if (!res.ok) throw new Error("Failed to bootstrap state from server");
        return await res.json();
    }

    async function pushToServer(studentId, operationalState, baseVersion, resolutionStrategy = null) {
        const res = await fetch(`${apiBaseUrl}/push`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-Device-ID": deviceId
            },
            keepalive: true,
            body: JSON.stringify({
                device_id: deviceId,
                operational_state: operationalState,
                base_version: baseVersion,
                resolution_strategy: resolutionStrategy
            })
        });

        const data = await res.json();

        if (res.status === 409 && data.status === "conflict") {
            return { ok: false, conflict: data };
        }

        if (!res.ok) {
            throw new Error(data.error || "Sync push failed");
        }

        // Update Dexie with clean server-confirmed version
        await store.saveLocalState(
            studentId,
            data.payload.operational_state,
            data.payload.state_version,
            false
        );
        await store.clearSyncedMutations(studentId);

        return { ok: true, payload: data.payload };
    }

    function scheduleSync(callback, delay = 1200) {
        if (debounceTimer) clearTimeout(debounceTimer);
        debounceTimer = setTimeout(() => {
            callback();
        }, delay);
    }

    return {
        fetchServerBootstrap,
        pushToServer,
        scheduleSync
    };
}