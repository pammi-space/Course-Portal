function createStudentDashboardApp(config) {
    const store = createDexieStore(config.dbName || "StateSyncIITMPortalDB");

    let deviceId = localStorage.getItem("statesync_device_id");
    if (!deviceId) {
        deviceId = "DEV-" + Math.random().toString(36).substring(2, 10).toUpperCase();
        localStorage.setItem("statesync_device_id", deviceId);
    }

    const syncEngine = createSyncEngine({
        store,
        deviceId,
        apiBaseUrl: config.apiBaseUrl || "/api/state"
    });

    return {
        mount(selector) {
            return new Vue({
                el: selector,
                delimiters: ["[[", "]]"],
                data() {
                    return {
                        loading: true,
                        isOnline: navigator.onLine,
                        simulateOffline: false, // Manual toggle to test offline transitions easily
                        syncStatus: "idle",   // idle | local_saved | syncing | offline | conflict | synced
                        deviceId,
                        student: null,
                        courses: [],
                        stateVersion: 1,
                        operationalState: null,
                        conflictData: null,
                        recoveryBanner: null,
                        lastSyncedAt: null,
                        videoPlaying: false,
                        videoTimer: null,
                        quizSubmittedScore: null,
                        authenticated: false,
                        authMode: "register", // 'register' | 'login'
                        authForm: {
                        name: "",
                        email: "",
                        password: ""
                    },
                    authError: "",
                    authSubmitting: false,
                     };
                    
                },
                computed: {
                    effectiveOnline() {
                        return this.isOnline && !this.simulateOffline;
                    },
                    activeCourse() {
                        if (!this.operationalState || !this.courses.length) return null;
                        const code = this.operationalState.navigation.active_course_code;
                        return this.courses.find(c => c.code === code) || this.courses[0];
                    },
                    activeWeekData() {
                        if (!this.activeCourse || !this.operationalState) return null;
                        const weekNum = this.operationalState.navigation.active_week;
                        const weeks = this.activeCourse.curriculum.weeks || [];
                        return weeks.find(w => w.week === weekNum) || weeks[0];
                    },
                    activeLesson() {
                        if (!this.activeWeekData || !this.operationalState) return null;
                        const lessonId = this.operationalState.navigation.active_lesson_id;
                        const lessons = this.activeWeekData.lessons || [];
                        return lessons.find(l => l.id === lessonId) || lessons[0];
                    },
                    currentQuizKey() {
                        if (!this.activeCourse || !this.activeWeekData) return "";
                        return `${this.activeCourse.code}_w${this.activeWeekData.week}`;
                    },
                    currentQuizAnswers() {
                        if (!this.operationalState || !this.currentQuizKey) return {};
                        return this.operationalState.unsaved_work.quiz_drafts[this.currentQuizKey] || {};
                    }
                },
                async created() {
                    this.$store = store;
                    this.$syncEngine = syncEngine;
                    this.initLifecycleListeners();
                    await this.bootstrapApplication();
                },
                beforeDestroy() {
                    if (this.videoTimer) clearInterval(this.videoTimer);
                },
                methods: {
                    initLifecycleListeners() {
                        window.addEventListener("online", () => {
                            this.isOnline = true;
                            if (this.effectiveOnline) this.syncNow();
                        });
                        window.addEventListener("offline", () => {
                            this.isOnline = false;
                            this.syncStatus = "offline";
                        });

                        // Capture state immediately on tab switch or browser close/crash
                        document.addEventListener("visibilitychange", () => {
                            if (document.visibilityState === "hidden") {
                                this.captureScrollPosition();
                                if (this.effectiveOnline) this.syncNow();
                            }
                        });

                        window.addEventListener("beforeunload", () => {
                            this.captureScrollPosition();
                            if (this.effectiveOnline && this.student && this.operationalState) {
                                syncEngine.pushToServer(
                                    this.student.id,
                                    this.operationalState,
                                    this.stateVersion
                                );
                            }
                        });

                        // Throttled scroll position capture
                        let scrollTimeout = null;
                        window.addEventListener("scroll", () => {
                            if (scrollTimeout) clearTimeout(scrollTimeout);
                            scrollTimeout = setTimeout(() => {
                                this.captureScrollPosition();
                            }, 400);
                        });
                    },

                    async bootstrapApplication() {
                        this.loading = true;
                        this.authError = "";
                        try {
                            const sessionRes = await fetch("/api/auth/session");
                            const sessionData = await sessionRes.json();

                            if (!sessionData.authenticated || !sessionData.student) {
                                this.authenticated = false;
                                this.student = null;
                                this.loading = false;
                                return;
                            }

                            this.authenticated = true;
                            this.student = sessionData.student;
                            await this.loadStudentWorkspace();
                        } catch (err) {
                            console.error("Bootstrap error:", err);
                            this.loading = false;
                        }
                    },

                    async submitAuth() {
                        this.authError = "";
                        this.authSubmitting = true;
                        const endpoint = this.authMode === "register" ? "/api/auth/register" : "/api/auth/login";
                        const payload =
                            this.authMode === "register"
                                ? {
                                    name: this.authForm.name,
                                    email: this.authForm.email,
                                    password: this.authForm.password
                                }
                                : {
                                    email: this.authForm.email,
                                    password: this.authForm.password
                                };

                        try {
                            const res = await fetch(endpoint, {
                                method: "POST",
                                headers: {
                                    "Content-Type": "application/json",
                                    "X-Device-ID": this.deviceId
                                },
                                body: JSON.stringify(payload)
                            });
                            const data = await res.json();
                            if (!res.ok) {
                                this.authError = data.error || "Authentication failed.";
                                this.authSubmitting = false;
                                return;
                            }

                            this.authenticated = true;
                            this.student = data.student;
                            this.authForm.password = "";
                            this.authSubmitting = false;
                            this.loading = true;
                            await this.loadStudentWorkspace();
                        } catch (err) {
                            this.authError = "Network error while authenticating.";
                            this.authSubmitting = false;
                        }
                    },

                    async logoutUser() {
                        if (this.videoTimer) clearInterval(this.videoTimer);
                        this.videoPlaying = false;
                        await fetch("/api/auth/logout", { method: "POST" });
                        this.authenticated = false;
                        this.student = null;
                        this.operationalState = null;
                        this.recoveryBanner = null;
                        this.conflictData = null;
                    },

                    async loadStudentWorkspace() {
                        const localRecord = await store.getLocalState(this.student.id);

                        if (this.effectiveOnline) {
                            const boot = await syncEngine.fetchServerBootstrap();
                            this.courses = boot.courses;
                            const serverSync = boot.sync_data;

                            if (localRecord && localRecord.isDirty) {
                                this.operationalState = localRecord.operationalState;
                                this.stateVersion = localRecord.stateVersion;
                                this.recoveryBanner = {
                                    cross_device_handoff: false,
                                    message: "Recovered unsaved offline changes from local IndexedDB. Syncing..."
                                };
                                await this.syncNow();
                            } else {
                                this.operationalState = serverSync.operational_state;
                                this.stateVersion = serverSync.state_version;
                                this.lastSyncedAt = serverSync.last_synced_at;
                                await store.saveLocalState(
                                    this.student.id,
                                    this.operationalState,
                                    this.stateVersion,
                                    false
                                );
                                if (boot.reconstruction && boot.reconstruction.has_unfinished_work) {
                                    this.recoveryBanner = boot.reconstruction;
                                }
                                this.syncStatus = "synced";
                            }
                        } else if (localRecord) {
                            this.operationalState = localRecord.operationalState;
                            this.stateVersion = localRecord.stateVersion;
                            this.syncStatus = "offline";
                        } else {
                            this.operationalState = {
                                navigation: {
                                    active_course_code: "CS2001",
                                    active_week: 1,
                                    active_tab: "lecture",
                                    active_lesson_id: "w1_l1"
                                },
                                ui_position: { scroll_y: 0, sidebar_collapsed: false, video_timestamp: 0 },
                                workflow_stage: { step: "watching_lecture", partially_completed: false },
                                unsaved_work: {
                                    quiz_drafts: {},
                                    scratchpad_text: "",
                                    calculator_expression: "",
                                    calculator_result: ""
                                },
                                permissions: { offline_sync_enabled: true, notifications_allowed: false }
                            };
                            this.syncStatus = "offline";
                        }

                        this.loading = false;
                        this.$nextTick(() => {
                            const savedY = this.operationalState?.ui_position?.scroll_y || 0;
                            window.scrollTo({ top: savedY, behavior: "smooth" });
                        });
                    },

                    async persistMutation(actionType, meta = {}) {
                        if (!this.student || !this.operationalState) return;
                        this.syncStatus = this.effectiveOnline ? "local_saved" : "offline";

                        await store.saveLocalState(
                            this.student.id,
                            this.operationalState,
                            this.stateVersion,
                            true
                        );
                        await store.logOfflineMutation(this.student.id, actionType, meta);

                        if (this.effectiveOnline) {
                            syncEngine.scheduleSync(() => this.syncNow(), 1000);
                        }
                    },

                    async syncNow(resolutionStrategy = null) {
                        if (!this.effectiveOnline || !this.student || !this.operationalState) return;
                        this.syncStatus = "syncing";

                        try {
                            const result = await syncEngine.pushToServer(
                                this.student.id,
                                this.operationalState,
                                this.stateVersion,
                                resolutionStrategy
                            );

                            if (!result.ok && result.conflict) {
                                this.syncStatus = "conflict";
                                this.conflictData = result.conflict;
                                return;
                            }

                            this.operationalState = result.payload.operational_state;
                            this.stateVersion = result.payload.state_version;
                            this.lastSyncedAt = result.payload.last_synced_at;
                            this.conflictData = null;
                            this.syncStatus = "synced";
                        } catch (err) {
                            console.error("Sync failed:", err);
                            this.syncStatus = "offline";
                        }
                    },

                    async resolveConflict(strategy) {
                        // strategy: 'keep_client' | 'keep_server' | 'merge'
                        if (strategy === "keep_server" && this.conflictData) {
                            this.operationalState = JSON.parse(
                                JSON.stringify(this.conflictData.server_state)
                            );
                        }
                        await this.syncNow(strategy);
                    },

                    toggleSimulatedOffline() {
                        this.simulateOffline = !this.simulateOffline;
                        if (this.effectiveOnline) {
                            this.syncNow();
                        } else {
                            this.syncStatus = "offline";
                        }
                    },

                    // --- Workspace State Mutators ---
                    selectCourse(courseCode) {
                        this.operationalState.navigation.active_course_code = courseCode;
                        this.operationalState.navigation.active_week = 1;
                        const course = this.courses.find(c => c.code === courseCode);
                        const firstLesson = course?.curriculum?.weeks?.[0]?.lessons?.[0];
                        this.operationalState.navigation.active_lesson_id = firstLesson ? firstLesson.id : "w1_l1";
                        this.operationalState.ui_position.video_timestamp = 0;
                        this.quizSubmittedScore = null;
                        this.persistMutation("SELECT_COURSE", { courseCode });
                    },

                    selectWeek(weekNum) {
                        this.operationalState.navigation.active_week = weekNum;
                        const weekObj = this.activeCourse?.curriculum?.weeks?.find(w => w.week === weekNum);
                        const firstLesson = weekObj?.lessons?.[0];
                        this.operationalState.navigation.active_lesson_id = firstLesson ? firstLesson.id : "";
                        this.operationalState.ui_position.video_timestamp = 0;
                        this.quizSubmittedScore = null;
                        this.persistMutation("SELECT_WEEK", { weekNum });
                    },

                    selectTab(tabName) {
                        this.operationalState.navigation.active_tab = tabName;
                        const stepMap = {
                            lecture: "watching_lecture",
                            assignment: "solving_quiz",
                            scratchpad: "taking_notes"
                        };
                        this.operationalState.workflow_stage.step = stepMap[tabName] || "watching_lecture";
                        this.persistMutation("SWITCH_TAB", { tabName });
                    },

                    selectLesson(lessonId) {
                        this.operationalState.navigation.active_lesson_id = lessonId;
                        this.operationalState.ui_position.video_timestamp = 0;
                        this.persistMutation("SELECT_LESSON", { lessonId });
                    },

                    toggleVideoPlayback() {
                        this.videoPlaying = !this.videoPlaying;
                        if (this.videoPlaying) {
                            this.videoTimer = setInterval(() => {
                                const maxDur = this.activeLesson?.duration || 900;
                                if (this.operationalState.ui_position.video_timestamp < maxDur) {
                                    this.operationalState.ui_position.video_timestamp += 1;
                                    if (this.operationalState.ui_position.video_timestamp % 5 === 0) {
                                        this.persistMutation("VIDEO_PROGRESS", {
                                            sec: this.operationalState.ui_position.video_timestamp
                                        });
                                    }
                                } else {
                                    this.videoPlaying = false;
                                    clearInterval(this.videoTimer);
                                }
                            }, 1000);
                        } else {
                            clearInterval(this.videoTimer);
                            this.persistMutation("VIDEO_PAUSE", {
                                sec: this.operationalState.ui_position.video_timestamp
                            });
                        }
                    },

                    seekVideo(seconds) {
                        this.operationalState.ui_position.video_timestamp = Number(seconds);
                        this.persistMutation("VIDEO_SEEK", { sec: seconds });
                    },

                    selectQuizOption(questionId, option) {
                        const key = this.currentQuizKey;
                        if (!this.operationalState.unsaved_work.quiz_drafts[key]) {
                            this.$set(this.operationalState.unsaved_work.quiz_drafts, key, {});
                        }
                        this.$set(this.operationalState.unsaved_work.quiz_drafts[key], questionId, option);
                        this.operationalState.workflow_stage.partially_completed = true;
                        this.persistMutation("QUIZ_DRAFT_UPDATE", { key, questionId, option });
                    },

                    submitQuiz() {
                        const questions = this.activeWeekData?.quiz || [];
                        const answers = this.currentQuizAnswers;
                        let correct = 0;
                        questions.forEach(q => {
                            if (answers[q.id] === q.answer) correct++;
                        });
                        this.quizSubmittedScore = `${correct} / ${questions.length}`;
                        this.operationalState.workflow_stage.partially_completed = false;
                        this.persistMutation("QUIZ_SUBMITTED", { score: this.quizSubmittedScore });
                    },

                    onScratchpadInput() {
                        this.operationalState.workflow_stage.partially_completed = true;
                        this.persistMutation("SCRATCHPAD_EDIT");
                    },

                    evaluateCalculator() {
                        const expr = this.operationalState.unsaved_work.calculator_expression || "";
                        try {
                            // Safe arithmetic characters only
                            if (/^[0-9+\-*/().\s]+$/.test(expr) && expr.trim()) {
                                const res = Function(`"use strict"; return (${expr})`)();
                                this.operationalState.unsaved_work.calculator_result = String(res);
                            } else {
                                this.operationalState.unsaved_work.calculator_result = "Invalid";
                            }
                        } catch {
                            this.operationalState.unsaved_work.calculator_result = "Error";
                        }
                        this.persistMutation("CALCULATOR_EVAL");
                    },

                    captureScrollPosition() {
                        if (!this.operationalState) return;
                        this.operationalState.ui_position.scroll_y = Math.round(window.scrollY);
                        store.saveLocalState(
                            this.student.id,
                            this.operationalState,
                            this.stateVersion,
                            true
                        );
                    },

                    formatTime(totalSec) {
                        const s = Number(totalSec || 0);
                        const mins = Math.floor(s / 60);
                        const secs = s % 60;
                        return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
                    }
                }
            });
        }
    };
}