// Dexie.js Local State & Outbox Queue Store
function createDexieStore(dbName = "StateSyncIITMPortalDB") {
    const db = new Dexie(dbName);

    db.version(1).stores({
        // Holds the latest active operational snapshot per student
        activeState: "studentId, stateVersion, updatedAt, isDirty",
        // Outbox queue for offline mutations so zero actions are lost
        mutationLog: "++id, studentId, actionType, timestamp, synced"
    });

    return {
        db,

        async getLocalState(studentId) {
            return await db.activeState.get(studentId);
        },

        async saveLocalState(studentId, operationalState, stateVersion, isDirty = true) {
            const record = {
                studentId,
                operationalState: JSON.parse(JSON.stringify(operationalState)),
                stateVersion,
                updatedAt: new Date().toISOString(),
                isDirty
            };
            await db.activeState.put(record);
            return record;
        },

        async logOfflineMutation(studentId, actionType, payload) {
            await db.mutationLog.add({
                studentId,
                actionType,
                payload,
                timestamp: new Date().toISOString(),
                synced: 0
            });
        },

        async getPendingMutations(studentId) {
            return await db.mutationLog
                .where({ studentId, synced: 0 })
                .toArray();
        },

        async clearSyncedMutations(studentId) {
            await db.mutationLog
                .where({ studentId, synced: 0 })
                .modify({ synced: 1 });
        }
    };
}