import EventKit
import Foundation

public enum EventKitTarget: String, Sendable, Equatable, Codable {
    case calendar
    case reminders

    public static func parse(_ raw: String) -> EventKitTarget? {
        switch raw.trimmingCharacters(in: .whitespacesAndNewlines).lowercased() {
        case "calendar", "calendar_event":
            return .calendar
        case "reminders", "reminder", "reminder_item", "todo":
            return .reminders
        default:
            return nil
        }
    }
}

public enum EventKitOperation: String, Sendable, Equatable, Codable {
    case create
    case update
    case complete
    case delete

    public static func parse(_ raw: String) -> EventKitOperation? {
        switch raw.trimmingCharacters(in: .whitespacesAndNewlines).lowercased() {
        case "create":
            return .create
        case "update", "modify", "edit":
            return .update
        case "complete":
            return .complete
        case "delete", "cancel":
            return .delete
        default:
            return nil
        }
    }
}

public enum EventKitStoreError: Error, LocalizedError, Sendable, Equatable {
    case noDefaultCalendar
    case noDefaultReminderList
    case itemNotFound(String)
    case permissionDenied

    public var errorDescription: String? {
        switch self {
        case .noDefaultCalendar:
            return "no_default_calendar"
        case .noDefaultReminderList:
            return "no_default_reminder_list"
        case .itemNotFound(let uid):
            return "item_not_found:\(uid)"
        case .permissionDenied:
            return "permission_denied"
        }
    }
}

public protocol EKEventStoreProtocol: Sendable {
    func authorizationStatus(for target: EventKitTarget) -> EventKitAuthState
    func requestFullAccess(for target: EventKitTarget) async throws -> Bool
    func fetchUpcomingEvents(from start: Date, to end: Date) async throws -> [EventKitRecord]
    func fetchIncompleteReminders() async throws -> [EventKitRecord]
    func createEvent(title: String, start: Date?, end: Date?, notes: String?) async throws -> EventKitRecord
    func updateEvent(uid: String, title: String?, start: Date?, end: Date?, notes: String?) async throws -> EventKitRecord
    func deleteEvent(uid: String) async throws
    func createReminder(title: String, due: Date?, notes: String?) async throws -> EventKitRecord
    func updateReminder(uid: String, title: String?, due: Date?, notes: String?) async throws -> EventKitRecord
    func completeReminder(uid: String) async throws -> EventKitRecord
    func deleteReminder(uid: String) async throws
}

/// Thread-safe ISO-8601 date parser/formatter supporting fractional seconds, explicit offsets,
/// and timezone-less local date-time strings.
public enum EventKitDateCodec: Sendable {
    public static func parseISO8601(_ raw: String?) -> Date? {
        guard let trimmed = raw?.trimmingCharacters(in: .whitespacesAndNewlines), !trimmed.isEmpty else {
            return nil
        }
        let fractional = ISO8601DateFormatter()
        fractional.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let date = fractional.date(from: trimmed) {
            return date
        }

        let standard = ISO8601DateFormatter()
        standard.formatOptions = [.withInternetDateTime]
        if let date = standard.date(from: trimmed) {
            return date
        }

        let local = DateFormatter()
        local.locale = Locale(identifier: "en_US_POSIX")
        local.timeZone = .current
        for pattern in [
            "yyyy-MM-dd'T'HH:mm:ss.SSS",
            "yyyy-MM-dd'T'HH:mm:ss",
            "yyyy-MM-dd'T'HH:mm",
            "yyyy-MM-dd HH:mm:ss",
            "yyyy-MM-dd HH:mm",
            "yyyy-MM-dd",
        ] {
            local.dateFormat = pattern
            if let date = local.date(from: trimmed) {
                return date
            }
        }
        return nil
    }

    public static func formatISO8601(_ date: Date) -> String {
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime]
        formatter.timeZone = .current
        return formatter.string(from: date)
    }
}

/// Production `EKEventStore` adapter serializing all EventKit accesses on a private `DispatchQueue`.
public final class SystemEventKitStore: EKEventStoreProtocol, @unchecked Sendable {
    private let queue = DispatchQueue(label: "com.megumin.desktop-pet.eventkit-store")
    private var backingStore: EKEventStore?

    public init() {}

    private func storeLocked() -> EKEventStore {
        if let backingStore {
            return backingStore
        }
        let created = EKEventStore()
        backingStore = created
        return created
    }

    public func authorizationStatus(for target: EventKitTarget) -> EventKitAuthState {
        let entityType: EKEntityType = (target == .calendar) ? .event : .reminder
        switch EKEventStore.authorizationStatus(for: entityType) {
        case .fullAccess:
            return .fullAccess
        case .denied:
            return .denied
        case .notDetermined:
            return .notDetermined
        case .restricted:
            return .restricted
        case .writeOnly:
            return .writeOnly
        @unknown default:
            return .denied
        }
    }

    public func requestFullAccess(for target: EventKitTarget) async throws -> Bool {
        try await withCheckedThrowingContinuation { continuation in
            queue.async {
                let store = self.storeLocked()
                let completion: @Sendable (Bool, (any Error)?) -> Void = { granted, error in
                    if let error {
                        continuation.resume(throwing: error)
                    } else {
                        continuation.resume(returning: granted)
                    }
                }
                switch target {
                case .calendar:
                    store.requestFullAccessToEvents(completion: completion)
                case .reminders:
                    store.requestFullAccessToReminders(completion: completion)
                }
            }
        }
    }

    public func fetchUpcomingEvents(from start: Date, to end: Date) async throws -> [EventKitRecord] {
        await withCheckedContinuation { continuation in
            queue.async {
                let store = self.storeLocked()
                let calendars = store.calendars(for: .event)
                guard !calendars.isEmpty else {
                    continuation.resume(returning: [])
                    return
                }
                let predicate = store.predicateForEvents(withStart: start, end: end, calendars: calendars)
                let events = store.events(matching: predicate)
                    .sorted { ($0.startDate ?? .distantFuture) < ($1.startDate ?? .distantFuture) }
                continuation.resume(returning: events.map(Self.makeRecord(from:)))
            }
        }
    }

    public func fetchIncompleteReminders() async throws -> [EventKitRecord] {
        await withCheckedContinuation { continuation in
            queue.async {
                let store = self.storeLocked()
                let calendars = store.calendars(for: .reminder)
                guard !calendars.isEmpty else {
                    continuation.resume(returning: [])
                    return
                }
                let predicate = store.predicateForIncompleteReminders(
                    withDueDateStarting: nil,
                    ending: nil,
                    calendars: calendars
                )
                store.fetchReminders(matching: predicate) { reminders in
                    let records = (reminders ?? []).map(Self.makeRecord(from:))
                    continuation.resume(returning: records)
                }
            }
        }
    }

    public func createEvent(title: String, start: Date?, end: Date?, notes: String?) async throws -> EventKitRecord {
        try await withCheckedThrowingContinuation { continuation in
            queue.async {
                let store = self.storeLocked()
                guard let calendar = store.defaultCalendarForNewEvents
                    ?? store.calendars(for: .event).first(where: { $0.allowsContentModifications }) else {
                    continuation.resume(throwing: EventKitStoreError.noDefaultCalendar)
                    return
                }
                let startDate = start ?? Date()
                let rawEnd = end ?? startDate.addingTimeInterval(3600)
                let endDate = rawEnd >= startDate ? rawEnd : startDate.addingTimeInterval(3600)

                let event = EKEvent(eventStore: store)
                event.calendar = calendar
                event.title = title
                event.startDate = startDate
                event.endDate = endDate
                event.notes = notes

                do {
                    try store.save(event, span: .thisEvent, commit: true)
                    continuation.resume(returning: Self.makeRecord(from: event))
                } catch {
                    continuation.resume(throwing: error)
                }
            }
        }
    }

    public func updateEvent(
        uid: String,
        title: String?,
        start: Date?,
        end: Date?,
        notes: String?
    ) async throws -> EventKitRecord {
        try await withCheckedThrowingContinuation { continuation in
            queue.async {
                let store = self.storeLocked()
                guard let event = Self.findEvent(in: store, uid: uid) else {
                    continuation.resume(throwing: EventKitStoreError.itemNotFound(uid))
                    return
                }
                if let title {
                    event.title = title
                }
                let existingDuration = max(0, (event.endDate ?? Date()).timeIntervalSince(event.startDate ?? Date()))
                if let start {
                    event.startDate = start
                    if let end {
                        event.endDate = end >= start ? end : start.addingTimeInterval(max(existingDuration, 3600))
                    } else {
                        event.endDate = start.addingTimeInterval(existingDuration > 0 ? existingDuration : 3600)
                    }
                } else if let end {
                    event.endDate = end
                }
                if let notes {
                    event.notes = notes
                }

                do {
                    try store.save(event, span: .thisEvent, commit: true)
                    continuation.resume(returning: Self.makeRecord(from: event))
                } catch {
                    continuation.resume(throwing: error)
                }
            }
        }
    }

    public func deleteEvent(uid: String) async throws {
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, any Error>) in
            queue.async {
                let store = self.storeLocked()
                guard let event = Self.findEvent(in: store, uid: uid) else {
                    continuation.resume(throwing: EventKitStoreError.itemNotFound(uid))
                    return
                }
                do {
                    try store.remove(event, span: .thisEvent, commit: true)
                    continuation.resume(returning: ())
                } catch {
                    continuation.resume(throwing: error)
                }
            }
        }
    }

    public func createReminder(title: String, due: Date?, notes: String?) async throws -> EventKitRecord {
        try await withCheckedThrowingContinuation { continuation in
            queue.async {
                let store = self.storeLocked()
                guard let calendar = store.defaultCalendarForNewReminders()
                    ?? store.calendars(for: .reminder).first(where: { $0.allowsContentModifications }) else {
                    continuation.resume(throwing: EventKitStoreError.noDefaultReminderList)
                    return
                }
                let reminder = EKReminder(eventStore: store)
                reminder.calendar = calendar
                reminder.title = title
                reminder.notes = notes
                if let due {
                    reminder.dueDateComponents = Calendar.current.dateComponents(
                        [.year, .month, .day, .hour, .minute, .second, .timeZone],
                        from: due
                    )
                }

                do {
                    try store.save(reminder, commit: true)
                    continuation.resume(returning: Self.makeRecord(from: reminder))
                } catch {
                    continuation.resume(throwing: error)
                }
            }
        }
    }

    public func updateReminder(uid: String, title: String?, due: Date?, notes: String?) async throws -> EventKitRecord {
        try await withCheckedThrowingContinuation { continuation in
            queue.async {
                let store = self.storeLocked()
                guard let reminder = Self.findReminder(in: store, uid: uid) else {
                    continuation.resume(throwing: EventKitStoreError.itemNotFound(uid))
                    return
                }
                if let title {
                    reminder.title = title
                }
                if let due {
                    reminder.dueDateComponents = Calendar.current.dateComponents(
                        [.year, .month, .day, .hour, .minute, .second, .timeZone],
                        from: due
                    )
                }
                if let notes {
                    reminder.notes = notes
                }

                do {
                    try store.save(reminder, commit: true)
                    continuation.resume(returning: Self.makeRecord(from: reminder))
                } catch {
                    continuation.resume(throwing: error)
                }
            }
        }
    }

    public func completeReminder(uid: String) async throws -> EventKitRecord {
        try await withCheckedThrowingContinuation { continuation in
            queue.async {
                let store = self.storeLocked()
                guard let reminder = Self.findReminder(in: store, uid: uid) else {
                    continuation.resume(throwing: EventKitStoreError.itemNotFound(uid))
                    return
                }
                reminder.isCompleted = true
                reminder.completionDate = Date()

                do {
                    try store.save(reminder, commit: true)
                    continuation.resume(returning: Self.makeRecord(from: reminder))
                } catch {
                    continuation.resume(throwing: error)
                }
            }
        }
    }

    public func deleteReminder(uid: String) async throws {
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, any Error>) in
            queue.async {
                let store = self.storeLocked()
                guard let reminder = Self.findReminder(in: store, uid: uid) else {
                    continuation.resume(throwing: EventKitStoreError.itemNotFound(uid))
                    return
                }
                do {
                    try store.remove(reminder, commit: true)
                    continuation.resume(returning: ())
                } catch {
                    continuation.resume(throwing: error)
                }
            }
        }
    }

    private static func findEvent(in store: EKEventStore, uid: String) -> EKEvent? {
        if let event = store.event(withIdentifier: uid) {
            return event
        }
        if let event = store.calendarItem(withIdentifier: uid) as? EKEvent {
            return event
        }
        return store.calendarItems(withExternalIdentifier: uid).compactMap { $0 as? EKEvent }.first
    }

    private static func findReminder(in store: EKEventStore, uid: String) -> EKReminder? {
        if let reminder = store.calendarItem(withIdentifier: uid) as? EKReminder {
            return reminder
        }
        return store.calendarItems(withExternalIdentifier: uid).compactMap { $0 as? EKReminder }.first
    }

    private static func makeRecord(from event: EKEvent) -> EventKitRecord {
        let uid = (event.eventIdentifier?.isEmpty == false) ? event.eventIdentifier! : event.calendarItemIdentifier
        return EventKitRecord(
            eventkitUid: uid,
            title: event.title ?? "",
            startIso: event.startDate.map(EventKitDateCodec.formatISO8601),
            endIso: event.endDate.map(EventKitDateCodec.formatISO8601),
            dueIso: nil,
            notes: event.notes,
            completed: false
        )
    }

    private static func makeRecord(from reminder: EKReminder) -> EventKitRecord {
        let dueDate = reminder.dueDateComponents.flatMap { Calendar.current.date(from: $0) }
        return EventKitRecord(
            eventkitUid: reminder.calendarItemIdentifier,
            title: reminder.title ?? "",
            startIso: nil,
            endIso: nil,
            dueIso: dueDate.map(EventKitDateCodec.formatISO8601),
            notes: reminder.notes,
            completed: reminder.isCompleted
        )
    }
}

private final class EventKitLifecycleBox: @unchecked Sendable {
    private let lock = NSLock()
    private var periodicTask: Task<Void, Never>?
    private var debounceTask: Task<Void, Never>?
    private var postWriteSyncTask: Task<Void, Never>?
    private var observerToken: (any NSObjectProtocol)?

    deinit {
        stopAll()
    }

    func setPeriodicTask(_ task: Task<Void, Never>?) {
        lock.lock()
        let old = periodicTask
        periodicTask = task
        lock.unlock()
        old?.cancel()
    }

    func setDebounceTask(_ task: Task<Void, Never>?) {
        lock.lock()
        let old = debounceTask
        debounceTask = task
        lock.unlock()
        old?.cancel()
    }

    func setPostWriteSyncTask(_ task: Task<Void, Never>?) {
        lock.lock()
        let old = postWriteSyncTask
        postWriteSyncTask = task
        lock.unlock()
        old?.cancel()
    }

    func setObserver(_ token: (any NSObjectProtocol)?) {
        lock.lock()
        let old = observerToken
        observerToken = token
        lock.unlock()
        if let old {
            NotificationCenter.default.removeObserver(old)
        }
    }

    func stopAll() {
        lock.lock()
        let t1 = periodicTask
        let t2 = debounceTask
        let t3 = postWriteSyncTask
        let obs = observerToken
        periodicTask = nil
        debounceTask = nil
        postWriteSyncTask = nil
        observerToken = nil
        lock.unlock()
        t1?.cancel()
        t2?.cancel()
        t3?.cancel()
        if let obs {
            NotificationCenter.default.removeObserver(obs)
        }
    }
}

/// Bridges macOS Calendar & Reminders with Studio via strictly read-only snapshot sync
/// (`POST /api/bridge/eventkit/sync`) and L2-approved reverse RPC execution
/// (`eventkit_action_requested` -> `POST /api/bridge/eventkit/callback`).
public actor EventKitBridgeService {
    public static let maxSyncedItemsPerCategory = 60
    public static let upcomingEventsWindowDays = 14
    public static let defaultSyncIntervalSeconds: TimeInterval = 300.0
    public static let defaultStoreChangedDebounceSeconds: TimeInterval = 1.0

    public let config: PetRuntimeConfig

    private let store: any EKEventStoreProtocol
    private let httpClient: any PetHTTPClientProtocol
    private let nowProvider: @Sendable () -> Date
    private let storeChangedDebounceSeconds: TimeInterval
    private let lifecycle = EventKitLifecycleBox()

    public init(
        config: PetRuntimeConfig,
        store: any EKEventStoreProtocol = SystemEventKitStore(),
        httpClient: any PetHTTPClientProtocol = URLSessionPetHTTPClient(),
        nowProvider: @escaping @Sendable () -> Date = { Date() },
        storeChangedDebounceSeconds: TimeInterval = EventKitBridgeService.defaultStoreChangedDebounceSeconds
    ) {
        self.config = config
        self.store = store
        self.httpClient = httpClient
        self.nowProvider = nowProvider
        self.storeChangedDebounceSeconds = storeChangedDebounceSeconds
    }

    public static func normalizeTarget(_ raw: String) -> EventKitTarget? {
        EventKitTarget.parse(raw)
    }

    public static func normalizeOperation(_ raw: String) -> EventKitOperation? {
        EventKitOperation.parse(raw)
    }

    /// Strictly read-only snapshot push to `POST /api/bridge/eventkit/sync`. Never mutates `EKEventStore`.
    @discardableResult
    public func syncReadOnlySnapshot() async -> Bool {
        let calendarAuth = store.authorizationStatus(for: .calendar)
        let remindersAuth = store.authorizationStatus(for: .reminders)

        var events: [EventKitRecord] = []
        if calendarAuth == .fullAccess {
            let start = nowProvider()
            let end = start.addingTimeInterval(TimeInterval(Self.upcomingEventsWindowDays) * 86_400.0)
            if let fetched = try? await store.fetchUpcomingEvents(from: start, to: end) {
                events = fetched.prefix(Self.maxSyncedItemsPerCategory).map(Self.redacted(_:))
            }
        }

        var reminders: [EventKitRecord] = []
        if remindersAuth == .fullAccess {
            if let fetched = try? await store.fetchIncompleteReminders() {
                reminders = fetched.prefix(Self.maxSyncedItemsPerCategory).map(Self.redacted(_:))
            }
        }

        let payload = EventKitSyncPayload(
            calendarAuth: calendarAuth.rawValue,
            remindersAuth: remindersAuth.rawValue,
            events: events,
            reminders: reminders
        )
        let url = config.studioURL(path: "/api/bridge/eventkit/sync")
        do {
            let (status, _) = try await httpClient.postJSON(url: url, body: payload, timeout: 5.0)
            return status == 200
        } catch {
            return false
        }
    }

    /// Starts listening for `.EKEventStoreChanged` (debounced 1.0s) and periodic read-only syncs.
    public func startPeriodicSync(intervalSeconds: TimeInterval = 300.0) {
        stop()

        let token = NotificationCenter.default.addObserver(
            forName: .EKEventStoreChanged,
            object: nil,
            queue: nil
        ) { [weak self] _ in
            Task {
                await self?.scheduleDebouncedSync()
            }
        }
        lifecycle.setObserver(token)

        let interval = max(1.0, intervalSeconds)
        let periodic = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: UInt64(interval * 1_000_000_000))
                guard !Task.isCancelled, let self else { break }
                _ = await self.syncReadOnlySnapshot()
            }
        }
        lifecycle.setPeriodicTask(periodic)
    }

    public func stop() {
        lifecycle.stopAll()
    }

    /// Executes an L2-approved `eventkit_action_requested` RPC, posts the redacted callback to
    /// `POST /api/bridge/eventkit/callback`, and triggers an async read-only resync on success.
    @discardableResult
    public func handleActionRequest(_ request: EventKitActionRequestedPayload) async -> EventKitCallbackPayload {
        guard let target = EventKitTarget.parse(request.target),
              let op = EventKitOperation.parse(request.op) else {
            let cb = EventKitCallbackPayload(
                bridgeReqId: request.bridgeReqId,
                ok: false,
                error: "unsupported_target_or_op"
            )
            await postCallback(cb)
            return cb
        }

        var auth = store.authorizationStatus(for: target)
        if auth == .notDetermined {
            let granted = (try? await store.requestFullAccess(for: target)) ?? false
            auth = store.authorizationStatus(for: target)
            if !granted || auth != .fullAccess {
                let cb = EventKitCallbackPayload(
                    bridgeReqId: request.bridgeReqId,
                    ok: false,
                    error: "permission_denied"
                )
                await postCallback(cb)
                return cb
            }
        } else if auth != .fullAccess {
            let cb = EventKitCallbackPayload(
                bridgeReqId: request.bridgeReqId,
                ok: false,
                error: "permission_denied"
            )
            await postCallback(cb)
            return cb
        }

        if target == .calendar && op == .complete {
            let cb = EventKitCallbackPayload(
                bridgeReqId: request.bridgeReqId,
                ok: false,
                error: "calendar_does_not_support_complete"
            )
            await postCallback(cb)
            return cb
        }

        let callback: EventKitCallbackPayload
        do {
            switch (target, op) {
            case (.calendar, .create):
                let title = Self.nonEmptyTrimmed(request.title) ?? "未命名日程"
                let start = EventKitDateCodec.parseISO8601(request.startIso)
                let end = EventKitDateCodec.parseISO8601(request.endIso)
                let created = try await store.createEvent(title: title, start: start, end: end, notes: request.notes)
                callback = EventKitCallbackPayload(
                    bridgeReqId: request.bridgeReqId,
                    ok: true,
                    eventkitUid: created.eventkitUid,
                    item: Self.redacted(created)
                )

            case (.calendar, .update):
                guard let uid = Self.nonEmptyTrimmed(request.eventkitUid) else {
                    callback = Self.missingUIDCallback(request.bridgeReqId)
                    break
                }
                let start = EventKitDateCodec.parseISO8601(request.startIso)
                let end = EventKitDateCodec.parseISO8601(request.endIso)
                let updated = try await store.updateEvent(
                    uid: uid,
                    title: request.title,
                    start: start,
                    end: end,
                    notes: request.notes
                )
                callback = EventKitCallbackPayload(
                    bridgeReqId: request.bridgeReqId,
                    ok: true,
                    eventkitUid: updated.eventkitUid,
                    item: Self.redacted(updated)
                )

            case (.calendar, .delete):
                guard let uid = Self.nonEmptyTrimmed(request.eventkitUid) else {
                    callback = Self.missingUIDCallback(request.bridgeReqId)
                    break
                }
                try await store.deleteEvent(uid: uid)
                callback = EventKitCallbackPayload(
                    bridgeReqId: request.bridgeReqId,
                    ok: true,
                    eventkitUid: uid,
                    item: nil
                )

            case (.calendar, .complete):
                callback = EventKitCallbackPayload(
                    bridgeReqId: request.bridgeReqId,
                    ok: false,
                    error: "calendar_does_not_support_complete"
                )

            case (.reminders, .create):
                let title = Self.nonEmptyTrimmed(request.title) ?? "未命名提醒"
                let due = EventKitDateCodec.parseISO8601(request.dueIso ?? request.startIso)
                let created = try await store.createReminder(title: title, due: due, notes: request.notes)
                callback = EventKitCallbackPayload(
                    bridgeReqId: request.bridgeReqId,
                    ok: true,
                    eventkitUid: created.eventkitUid,
                    item: Self.redacted(created)
                )

            case (.reminders, .update):
                guard let uid = Self.nonEmptyTrimmed(request.eventkitUid) else {
                    callback = Self.missingUIDCallback(request.bridgeReqId)
                    break
                }
                let due = EventKitDateCodec.parseISO8601(request.dueIso ?? request.startIso)
                let updated = try await store.updateReminder(
                    uid: uid,
                    title: request.title,
                    due: due,
                    notes: request.notes
                )
                callback = EventKitCallbackPayload(
                    bridgeReqId: request.bridgeReqId,
                    ok: true,
                    eventkitUid: updated.eventkitUid,
                    item: Self.redacted(updated)
                )

            case (.reminders, .complete):
                guard let uid = Self.nonEmptyTrimmed(request.eventkitUid) else {
                    callback = Self.missingUIDCallback(request.bridgeReqId)
                    break
                }
                let completed = try await store.completeReminder(uid: uid)
                callback = EventKitCallbackPayload(
                    bridgeReqId: request.bridgeReqId,
                    ok: true,
                    eventkitUid: completed.eventkitUid,
                    item: Self.redacted(completed)
                )

            case (.reminders, .delete):
                guard let uid = Self.nonEmptyTrimmed(request.eventkitUid) else {
                    callback = Self.missingUIDCallback(request.bridgeReqId)
                    break
                }
                try await store.deleteReminder(uid: uid)
                callback = EventKitCallbackPayload(
                    bridgeReqId: request.bridgeReqId,
                    ok: true,
                    eventkitUid: uid,
                    item: nil
                )
            }
        } catch {
            let rawMessage = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
            callback = EventKitCallbackPayload(
                bridgeReqId: request.bridgeReqId,
                ok: false,
                error: SecretRedactor.redact(rawMessage)
            )
        }

        await postCallback(callback)

        if callback.ok {
            let resync = Task { [weak self] in
                guard !Task.isCancelled, let self else { return }
                _ = await self.syncReadOnlySnapshot()
            }
            lifecycle.setPostWriteSyncTask(resync)
        }

        return callback
    }

    private func scheduleDebouncedSync() {
        let delay = max(0.01, storeChangedDebounceSeconds)
        let task = Task { [weak self] in
            try? await Task.sleep(nanoseconds: UInt64(delay * 1_000_000_000))
            guard !Task.isCancelled, let self else { return }
            _ = await self.syncReadOnlySnapshot()
        }
        lifecycle.setDebounceTask(task)
    }

    private func postCallback(_ payload: EventKitCallbackPayload) async {
        let url = config.studioURL(path: "/api/bridge/eventkit/callback")
        _ = try? await httpClient.postJSON(url: url, body: payload, timeout: 5.0)
    }

    private static func missingUIDCallback(_ bridgeReqId: String) -> EventKitCallbackPayload {
        EventKitCallbackPayload(bridgeReqId: bridgeReqId, ok: false, error: "missing_eventkit_uid")
    }

    private static func nonEmptyTrimmed(_ raw: String?) -> String? {
        guard let raw else { return nil }
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        return trimmed.isEmpty ? nil : trimmed
    }

    private static func redacted(_ record: EventKitRecord) -> EventKitRecord {
        EventKitRecord(
            eventkitUid: record.eventkitUid,
            title: SecretRedactor.redact(record.title),
            startIso: record.startIso,
            endIso: record.endIso,
            dueIso: record.dueIso,
            notes: record.notes.map { SecretRedactor.redact($0) },
            completed: record.completed
        )
    }
}

private struct EventKitSyncPayload: Encodable, Sendable {
    let calendarAuth: String
    let remindersAuth: String
    let events: [EventKitRecord]
    let reminders: [EventKitRecord]

    enum CodingKeys: String, CodingKey {
        case calendarAuth = "calendar_auth"
        case remindersAuth = "reminders_auth"
        case events
        case reminders
    }
}
