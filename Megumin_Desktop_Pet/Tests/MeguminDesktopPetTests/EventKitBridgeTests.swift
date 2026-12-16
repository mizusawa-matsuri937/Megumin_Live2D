import Foundation
import XCTest
@testable import MeguminDesktopPet

private struct RecordedEventKitRequest: Sendable {
    let method: String
    let url: URL
    let bodyData: Data?

    func jsonObject() -> [String: Any]? {
        guard let bodyData else { return nil }
        return (try? JSONSerialization.jsonObject(with: bodyData, options: [])) as? [String: Any]
    }
}

private final class MockHTTPClient: PetHTTPClientProtocol, @unchecked Sendable {
    private let lock = NSLock()
    private var recorded: [RecordedEventKitRequest] = []
    private var postHandler: @Sendable (URL, Data) throws -> (Int, Data)

    init(postHandler: @escaping @Sendable (URL, Data) throws -> (Int, Data) = { _, _ in (200, Data(#"{"ok":true}"#.utf8)) }) {
        self.postHandler = postHandler
    }

    func setPostHandler(_ handler: @escaping @Sendable (URL, Data) throws -> (Int, Data)) {
        lock.lock()
        postHandler = handler
        lock.unlock()
    }

    var requests: [RecordedEventKitRequest] {
        lock.lock()
        defer { lock.unlock() }
        return recorded
    }

    func posts(path: String) -> [RecordedEventKitRequest] {
        requests.filter { $0.method == "POST" && $0.url.path == path }
    }

    func get(url: URL, timeout: TimeInterval) async throws -> (Int, Data) {
        lock.withLock {
            recorded.append(RecordedEventKitRequest(method: "GET", url: url, bodyData: nil))
        }
        return (200, Data("{}".utf8))
    }

    func postJSON(url: URL, bodyData: Data, timeout: TimeInterval) async throws -> (Int, Data) {
        let handler = lock.withLock {
            recorded.append(RecordedEventKitRequest(method: "POST", url: url, bodyData: bodyData))
            return postHandler
        }
        return try handler(url, bodyData)
    }
}

private final class MockEventKitStore: EKEventStoreProtocol, @unchecked Sendable {
    private let lock = NSLock()
    private var calendarAuth: EventKitAuthState
    private var remindersAuth: EventKitAuthState
    private var grantOnRequest: Bool
    private var events: [String: EventKitRecord] = [:]
    private var eventOrder: [String] = []
    private var reminders: [String: EventKitRecord] = [:]
    private var reminderOrder: [String] = []
    private var nextId = 1

    private var _requestAccessCalls: [EventKitTarget] = []
    private var _fetchEventsCount = 0
    private var _fetchRemindersCount = 0
    private var _mutationCount = 0

    init(
        calendarAuth: EventKitAuthState = .fullAccess,
        remindersAuth: EventKitAuthState = .fullAccess,
        grantOnRequest: Bool = true
    ) {
        self.calendarAuth = calendarAuth
        self.remindersAuth = remindersAuth
        self.grantOnRequest = grantOnRequest
    }

    var requestAccessCalls: [EventKitTarget] {
        lock.lock(); defer { lock.unlock() }; return _requestAccessCalls
    }
    var fetchEventsCount: Int {
        lock.lock(); defer { lock.unlock() }; return _fetchEventsCount
    }
    var fetchRemindersCount: Int {
        lock.lock(); defer { lock.unlock() }; return _fetchRemindersCount
    }
    var mutationCount: Int {
        lock.lock(); defer { lock.unlock() }; return _mutationCount
    }

    func seedEvents(_ items: [EventKitRecord]) {
        lock.lock()
        events.removeAll()
        eventOrder.removeAll()
        for item in items {
            events[item.eventkitUid] = item
            eventOrder.append(item.eventkitUid)
        }
        lock.unlock()
    }

    func seedReminders(_ items: [EventKitRecord]) {
        lock.lock()
        reminders.removeAll()
        reminderOrder.removeAll()
        for item in items {
            reminders[item.eventkitUid] = item
            reminderOrder.append(item.eventkitUid)
        }
        lock.unlock()
    }

    func setAuth(calendar: EventKitAuthState? = nil, reminders: EventKitAuthState? = nil, grantOnRequest: Bool? = nil) {
        lock.lock()
        if let calendar { self.calendarAuth = calendar }
        if let reminders { self.remindersAuth = reminders }
        if let grantOnRequest { self.grantOnRequest = grantOnRequest }
        lock.unlock()
    }

    func authorizationStatus(for target: EventKitTarget) -> EventKitAuthState {
        lock.lock()
        defer { lock.unlock() }
        return target == .calendar ? calendarAuth : remindersAuth
    }

    func requestFullAccess(for target: EventKitTarget) async throws -> Bool {
        lock.withLock {
            _requestAccessCalls.append(target)
            let newState: EventKitAuthState = grantOnRequest ? .fullAccess : .denied
            if target == .calendar {
                calendarAuth = newState
            } else {
                remindersAuth = newState
            }
            return grantOnRequest
        }
    }

    func fetchUpcomingEvents(from start: Date, to end: Date) async throws -> [EventKitRecord] {
        lock.withLock {
            _fetchEventsCount += 1
            return eventOrder.compactMap { events[$0] }
        }
    }

    func fetchIncompleteReminders() async throws -> [EventKitRecord] {
        lock.withLock {
            _fetchRemindersCount += 1
            return reminderOrder.compactMap { reminders[$0] }.filter { !$0.completed }
        }
    }

    func createEvent(title: String, start: Date?, end: Date?, notes: String?) async throws -> EventKitRecord {
        lock.withLock {
            _mutationCount += 1
            let uid = "cal-\(nextId)"
            nextId += 1
            let record = EventKitRecord(
                eventkitUid: uid,
                title: title,
                startIso: start.map(EventKitDateCodec.formatISO8601),
                endIso: end.map(EventKitDateCodec.formatISO8601),
                notes: notes,
                completed: false
            )
            events[uid] = record
            eventOrder.append(uid)
            return record
        }
    }

    func updateEvent(uid: String, title: String?, start: Date?, end: Date?, notes: String?) async throws -> EventKitRecord {
        try lock.withLock {
            guard let existing = events[uid] else {
                throw EventKitStoreError.itemNotFound(uid)
            }
            _mutationCount += 1
            let updated = EventKitRecord(
                eventkitUid: uid,
                title: title ?? existing.title,
                startIso: start.map(EventKitDateCodec.formatISO8601) ?? existing.startIso,
                endIso: end.map(EventKitDateCodec.formatISO8601) ?? existing.endIso,
                notes: notes ?? existing.notes,
                completed: false
            )
            events[uid] = updated
            return updated
        }
    }

    func deleteEvent(uid: String) async throws {
        try lock.withLock {
            guard events.removeValue(forKey: uid) != nil else {
                throw EventKitStoreError.itemNotFound(uid)
            }
            _mutationCount += 1
            eventOrder.removeAll { $0 == uid }
        }
    }

    func createReminder(title: String, due: Date?, notes: String?) async throws -> EventKitRecord {
        lock.withLock {
            _mutationCount += 1
            let uid = "rem-\(nextId)"
            nextId += 1
            let record = EventKitRecord(
                eventkitUid: uid,
                title: title,
                dueIso: due.map(EventKitDateCodec.formatISO8601),
                notes: notes,
                completed: false
            )
            reminders[uid] = record
            reminderOrder.append(uid)
            return record
        }
    }

    func updateReminder(uid: String, title: String?, due: Date?, notes: String?) async throws -> EventKitRecord {
        try lock.withLock {
            guard let existing = reminders[uid] else {
                throw EventKitStoreError.itemNotFound(uid)
            }
            _mutationCount += 1
            let updated = EventKitRecord(
                eventkitUid: uid,
                title: title ?? existing.title,
                dueIso: due.map(EventKitDateCodec.formatISO8601) ?? existing.dueIso,
                notes: notes ?? existing.notes,
                completed: existing.completed
            )
            reminders[uid] = updated
            return updated
        }
    }

    func completeReminder(uid: String) async throws -> EventKitRecord {
        try lock.withLock {
            guard let existing = reminders[uid] else {
                throw EventKitStoreError.itemNotFound(uid)
            }
            _mutationCount += 1
            let completed = EventKitRecord(
                eventkitUid: uid,
                title: existing.title,
                dueIso: existing.dueIso,
                notes: existing.notes,
                completed: true
            )
            reminders[uid] = completed
            return completed
        }
    }

    func deleteReminder(uid: String) async throws {
        try lock.withLock {
            guard reminders.removeValue(forKey: uid) != nil else {
                throw EventKitStoreError.itemNotFound(uid)
            }
            _mutationCount += 1
            reminderOrder.removeAll { $0 == uid }
        }
    }
}

final class EventKitBridgeTests: XCTestCase {
    private let config = PetRuntimeConfig(
        studioPort: 19790,
        ttsPort: 19761,
        repoRoot: URL(fileURLWithPath: "/tmp/megumin-test-repo", isDirectory: true)
    )

    func testSyncReadOnlySnapshotFullAccessCapAndRedaction() async throws {
        let store = MockEventKitStore(calendarAuth: .fullAccess, remindersAuth: .fullAccess)
        let skToken = "sk-proj-" + "SyntheticSecretValue9876543210"
        let ghpToken = "ghp_" + "AbCdEf0123456789GhIjKlMnOpQrSt"

        store.seedEvents((0..<75).map { i in
            EventKitRecord(
                eventkitUid: "e-\(i)",
                title: i == 0 ? "Sync with \(skToken)" : "Meeting \(i)",
                notes: i == 1 ? ("password=" + "SuperSecretPass99!") : "ok"
            )
        })
        store.seedReminders((0..<70).map { i in
            EventKitRecord(
                eventkitUid: "r-\(i)",
                title: i == 0 ? "Rotate \(ghpToken)" : "Todo \(i)",
                notes: "normal note"
            )
        })

        let http = MockHTTPClient()
        let service = EventKitBridgeService(config: config, store: store, httpClient: http)

        let ok = await service.syncReadOnlySnapshot()
        XCTAssertTrue(ok)
        XCTAssertEqual(store.mutationCount, 0)
        XCTAssertEqual(store.fetchEventsCount, 1)
        XCTAssertEqual(store.fetchRemindersCount, 1)

        let syncPosts = http.posts(path: "/api/bridge/eventkit/sync")
        XCTAssertEqual(syncPosts.count, 1)
        let body = try XCTUnwrap(syncPosts[0].jsonObject())
        XCTAssertEqual(body["calendar_auth"] as? String, "full_access")
        XCTAssertEqual(body["reminders_auth"] as? String, "full_access")

        let events = try XCTUnwrap(body["events"] as? [[String: Any]])
        let reminders = try XCTUnwrap(body["reminders"] as? [[String: Any]])
        XCTAssertEqual(events.count, 60)
        XCTAssertEqual(reminders.count, 60)

        let rawText = String(data: try XCTUnwrap(syncPosts[0].bodyData), encoding: .utf8) ?? ""
        XCTAssertFalse(rawText.contains(skToken))
        XCTAssertFalse(rawText.contains(ghpToken))
        XCTAssertFalse(rawText.contains("SuperSecretPass99!"))
        XCTAssertTrue(rawText.contains(SecretRedactor.placeholder))

        await service.stop()
    }

    func testSyncReadOnlySnapshotNotDeterminedAndDenied() async throws {
        let store = MockEventKitStore(calendarAuth: .notDetermined, remindersAuth: .denied)
        store.seedEvents([EventKitRecord(eventkitUid: "e-1", title: "Hidden")])
        store.seedReminders([EventKitRecord(eventkitUid: "r-1", title: "Hidden")])
        let http = MockHTTPClient()
        let service = EventKitBridgeService(config: config, store: store, httpClient: http)

        let ok = await service.syncReadOnlySnapshot()
        XCTAssertTrue(ok)
        XCTAssertEqual(store.fetchEventsCount, 0)
        XCTAssertEqual(store.fetchRemindersCount, 0)
        XCTAssertTrue(store.requestAccessCalls.isEmpty)
        XCTAssertEqual(store.mutationCount, 0)

        let body = try XCTUnwrap(http.posts(path: "/api/bridge/eventkit/sync").first?.jsonObject())
        XCTAssertEqual(body["calendar_auth"] as? String, "not_determined")
        XCTAssertEqual(body["reminders_auth"] as? String, "denied")
        XCTAssertEqual((body["events"] as? [[String: Any]])?.count, 0)
        XCTAssertEqual((body["reminders"] as? [[String: Any]])?.count, 0)

        // HTTP failure returns false cleanly
        http.setPostHandler { _, _ in (500, Data()) }
        let failed = await service.syncReadOnlySnapshot()
        XCTAssertFalse(failed)

        await service.stop()
    }

    func testHandleActionRequestCalendarCRUDAndAliases() async throws {
        let store = MockEventKitStore(calendarAuth: .fullAccess, remindersAuth: .fullAccess)
        let http = MockHTTPClient()
        let service = EventKitBridgeService(config: config, store: store, httpClient: http)

        let aiza = "AIza" + "SySyntheticEventKitKey0123456789"
        let created = await service.handleActionRequest(EventKitActionRequestedPayload(
            bridgeReqId: "ek_c1",
            target: "calendar",
            op: "create",
            title: "Launch Review \(aiza)",
            startIso: "2026-12-16T09:00:00+08:00",
            endIso: "2026-12-16T10:00:00+08:00",
            notes: "Bring slides"
        ))
        XCTAssertTrue(created.ok)
        XCTAssertEqual(created.bridgeReqId, "ek_c1")
        XCTAssertFalse(created.eventkitUid.isEmpty)
        XCTAssertEqual(created.item?.title, "Launch Review \(SecretRedactor.placeholder)")

        let modified = await service.handleActionRequest(EventKitActionRequestedPayload(
            bridgeReqId: "ek_c2",
            target: "calendar_event",
            op: "modify",
            title: "Updated Review",
            eventkitUid: created.eventkitUid
        ))
        XCTAssertTrue(modified.ok)
        XCTAssertEqual(modified.item?.title, "Updated Review")

        let edited = await service.handleActionRequest(EventKitActionRequestedPayload(
            bridgeReqId: "ek_c3",
            target: "calendar",
            op: "edit",
            notes: "Updated notes",
            eventkitUid: created.eventkitUid
        ))
        XCTAssertTrue(edited.ok)
        XCTAssertEqual(edited.item?.notes, "Updated notes")

        let mutationsBeforeComplete = store.mutationCount
        let completeUnsupported = await service.handleActionRequest(EventKitActionRequestedPayload(
            bridgeReqId: "ek_c4",
            target: "calendar",
            op: "complete",
            eventkitUid: created.eventkitUid
        ))
        XCTAssertFalse(completeUnsupported.ok)
        XCTAssertEqual(completeUnsupported.error, "calendar_does_not_support_complete")
        XCTAssertEqual(store.mutationCount, mutationsBeforeComplete)

        let cancelled = await service.handleActionRequest(EventKitActionRequestedPayload(
            bridgeReqId: "ek_c5",
            target: "calendar_event",
            op: "cancel",
            eventkitUid: created.eventkitUid
        ))
        XCTAssertTrue(cancelled.ok)
        XCTAssertEqual(cancelled.eventkitUid, created.eventkitUid)

        // Direct `delete`
        let second = await service.handleActionRequest(EventKitActionRequestedPayload(
            bridgeReqId: "ek_c6",
            target: "calendar",
            op: "create",
            title: "Second"
        ))
        let deleted = await service.handleActionRequest(EventKitActionRequestedPayload(
            bridgeReqId: "ek_c7",
            target: "calendar",
            op: "delete",
            eventkitUid: second.eventkitUid
        ))
        XCTAssertTrue(deleted.ok)

        let callbacks = http.posts(path: "/api/bridge/eventkit/callback")
        XCTAssertEqual(callbacks.count, 7)
        let firstCallback = try XCTUnwrap(callbacks[0].jsonObject())
        XCTAssertEqual(firstCallback["ok"] as? Bool, true)
        XCTAssertEqual(firstCallback["eventkit_uid"] as? String, created.eventkitUid)

        await service.stop()
    }

    func testHandleActionRequestRemindersCRUDAndAliases() async throws {
        let store = MockEventKitStore(calendarAuth: .fullAccess, remindersAuth: .fullAccess)
        let http = MockHTTPClient()
        let service = EventKitBridgeService(config: config, store: store, httpClient: http)

        let created = await service.handleActionRequest(EventKitActionRequestedPayload(
            bridgeReqId: "ek_r1",
            target: "reminders",
            op: "create",
            title: "Buy snacks",
            dueIso: "2026-12-16T18:00:00Z",
            notes: "Crimson flavor"
        ))
        XCTAssertTrue(created.ok)
        XCTAssertFalse(created.eventkitUid.isEmpty)

        let updated = await service.handleActionRequest(EventKitActionRequestedPayload(
            bridgeReqId: "ek_r2",
            target: "reminder_item",
            op: "modify",
            title: "Buy melonpan",
            eventkitUid: created.eventkitUid
        ))
        XCTAssertTrue(updated.ok)
        XCTAssertEqual(updated.item?.title, "Buy melonpan")

        let completed = await service.handleActionRequest(EventKitActionRequestedPayload(
            bridgeReqId: "ek_r3",
            target: "todo",
            op: "complete",
            eventkitUid: created.eventkitUid
        ))
        XCTAssertTrue(completed.ok)
        XCTAssertEqual(completed.item?.completed, true)

        let deleted = await service.handleActionRequest(EventKitActionRequestedPayload(
            bridgeReqId: "ek_r4",
            target: "reminder",
            op: "delete",
            eventkitUid: created.eventkitUid
        ))
        XCTAssertTrue(deleted.ok)

        let callbacks = http.posts(path: "/api/bridge/eventkit/callback")
        XCTAssertEqual(callbacks.count, 4)

        await service.stop()
    }

    func testNotDeterminedAndDeniedTCCFlows() async throws {
        // Granted once -> executes
        let grantStore = MockEventKitStore(calendarAuth: .notDetermined, grantOnRequest: true)
        let grantHTTP = MockHTTPClient()
        let grantService = EventKitBridgeService(config: config, store: grantStore, httpClient: grantHTTP)

        let okRes = await grantService.handleActionRequest(EventKitActionRequestedPayload(
            bridgeReqId: "ek_tcc_1",
            target: "calendar",
            op: "create",
            title: "Allowed Event"
        ))
        XCTAssertTrue(okRes.ok)
        XCTAssertEqual(grantStore.requestAccessCalls, [.calendar])
        XCTAssertEqual(grantStore.mutationCount, 1)
        await grantService.stop()

        // Denied after prompt -> permission_denied, 0 writes
        let denyPromptStore = MockEventKitStore(remindersAuth: .notDetermined, grantOnRequest: false)
        let denyPromptHTTP = MockHTTPClient()
        let denyPromptService = EventKitBridgeService(config: config, store: denyPromptStore, httpClient: denyPromptHTTP)

        let deniedPromptRes = await denyPromptService.handleActionRequest(EventKitActionRequestedPayload(
            bridgeReqId: "ek_tcc_2",
            target: "reminders",
            op: "create",
            title: "Blocked Reminder"
        ))
        XCTAssertFalse(deniedPromptRes.ok)
        XCTAssertEqual(deniedPromptRes.error, "permission_denied")
        XCTAssertEqual(denyPromptStore.requestAccessCalls, [.reminders])
        XCTAssertEqual(denyPromptStore.mutationCount, 0)
        XCTAssertEqual(denyPromptHTTP.posts(path: "/api/bridge/eventkit/callback").count, 1)
        await denyPromptService.stop()

        // Already denied -> permission_denied, 0 writes, 0 requestFullAccess
        let preDeniedStore = MockEventKitStore(calendarAuth: .denied, remindersAuth: .restricted)
        let preDeniedHTTP = MockHTTPClient()
        let preDeniedService = EventKitBridgeService(config: config, store: preDeniedStore, httpClient: preDeniedHTTP)

        let res1 = await preDeniedService.handleActionRequest(EventKitActionRequestedPayload(
            bridgeReqId: "ek_tcc_3",
            target: "calendar",
            op: "create",
            title: "Nope"
        ))
        let res2 = await preDeniedService.handleActionRequest(EventKitActionRequestedPayload(
            bridgeReqId: "ek_tcc_4",
            target: "reminders",
            op: "create",
            title: "Nope"
        ))
        XCTAssertFalse(res1.ok)
        XCTAssertEqual(res1.error, "permission_denied")
        XCTAssertFalse(res2.ok)
        XCTAssertEqual(res2.error, "permission_denied")
        XCTAssertTrue(preDeniedStore.requestAccessCalls.isEmpty)
        XCTAssertEqual(preDeniedStore.mutationCount, 0)
        await preDeniedService.stop()
    }

    func testMissingEventKitUIDAndUnsupportedTargetOrOp() async {
        let store = MockEventKitStore(calendarAuth: .fullAccess, remindersAuth: .fullAccess)
        let http = MockHTTPClient()
        let service = EventKitBridgeService(config: config, store: store, httpClient: http)

        for (target, op) in [("calendar", "update"), ("calendar", "delete"), ("reminders", "update"), ("reminders", "complete"), ("reminders", "delete")] {
            for uid in [nil, "", "   "] as [String?] {
                let res = await service.handleActionRequest(EventKitActionRequestedPayload(
                    bridgeReqId: "ek_missing_\(target)_\(op)",
                    target: target,
                    op: op,
                    eventkitUid: uid
                ))
                XCTAssertFalse(res.ok)
                XCTAssertEqual(res.error, "missing_eventkit_uid")
            }
        }

        let badTarget = await service.handleActionRequest(EventKitActionRequestedPayload(
            bridgeReqId: "ek_bad_1",
            target: "notes",
            op: "create"
        ))
        XCTAssertFalse(badTarget.ok)
        XCTAssertEqual(badTarget.error, "unsupported_target_or_op")

        let badOp = await service.handleActionRequest(EventKitActionRequestedPayload(
            bridgeReqId: "ek_bad_2",
            target: "calendar",
            op: "archive"
        ))
        XCTAssertFalse(badOp.ok)
        XCTAssertEqual(badOp.error, "unsupported_target_or_op")

        // Non-existent UID returns clean store error
        let notFound = await service.handleActionRequest(EventKitActionRequestedPayload(
            bridgeReqId: "ek_nf",
            target: "calendar",
            op: "update",
            title: "Ghost",
            eventkitUid: "does-not-exist"
        ))
        XCTAssertFalse(notFound.ok)
        XCTAssertEqual(notFound.error, "item_not_found:does-not-exist")

        XCTAssertEqual(store.mutationCount, 0)
        await service.stop()
    }

    func testISO8601DateParsing() throws {
        let utc = try XCTUnwrap(EventKitDateCodec.parseISO8601("2026-12-16T09:30:00Z"))
        let plusEight = try XCTUnwrap(EventKitDateCodec.parseISO8601("2026-12-16T17:30:00+08:00"))
        let minusFive = try XCTUnwrap(EventKitDateCodec.parseISO8601("2026-12-16T04:30:00-05:00"))
        let fractional = try XCTUnwrap(EventKitDateCodec.parseISO8601("2026-12-16T09:30:00.250Z"))

        XCTAssertEqual(utc.timeIntervalSince1970, plusEight.timeIntervalSince1970, accuracy: 0.001)
        XCTAssertEqual(utc.timeIntervalSince1970, minusFive.timeIntervalSince1970, accuracy: 0.001)
        XCTAssertEqual(fractional.timeIntervalSince(utc), 0.25, accuracy: 0.001)

        XCTAssertNil(EventKitDateCodec.parseISO8601(nil))
        XCTAssertNil(EventKitDateCodec.parseISO8601("   "))
        XCTAssertNil(EventKitDateCodec.parseISO8601("not-a-date"))
    }
}
