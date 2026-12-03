import AppKit
import DesklingEvents

/// Rex keeps an agent's terminal on its own background server, so no app sits above the agent, and only
/// Rex knows which tab it is in. Deskling asks Rex through the `rex` command Rex installed.
/// Showing a tab and marking it unread need Remote Control on in Rex's settings; without it Rex is only brought forward.
enum RexApp {
    static let appID = "com.superlogical.rex"

    /// A pane ID exactly as Rex writes it, "block:" and a UUID. Any process on the Mac can post events,
    /// so nothing else is ever passed to `rex`.
    static func block(_ string: String?) -> String? {
        guard let string, string.hasPrefix("block:"), UUID(uuidString: String(string.dropFirst("block:".count))) != nil
        else { return nil }
        return string
    }

    /// Takes you to the agent's pane: focuses it, has the Rex app show its tab, and brings Rex forward.
    /// False if the agent is not in Rex or Rex is not installed.
    @MainActor
    static func goTo(_ rexBlock: String?) -> Bool {
        guard let block = block(rexBlock), let rex = command(),
              let app = NSWorkspace.shared.urlForApplication(withBundleIdentifier: appID)
        else { return false }
        DispatchQueue.global(qos: .userInitiated).async {
            run(rex, ["focus", "-s", block, block])
            if let (client, session) = appClient(rex, for: block),
               let window = string(run(rex, ["block", "inspect", block, "--json"]), at: "block", "window_id") {
                run(rex, ["-C", client, "do", "session.select", "session_id=\(session)", "window_id=\(window)"])
            }
            AgentApp.bringForward(app)
        }
        return true
    }

    /// Marks the agent's tab unread in the Rex app, so the tab shows something is waiting too.
    static func markWaiting(_ rexBlock: String?) {
        guard let block = block(rexBlock), let rex = command() else { return }
        DispatchQueue.global(qos: .utility).async {
            guard let (client, _) = appClient(rex, for: block) else { return }
            run(rex, ["-C", client, "do", "client.tab.unread", "block_id=\(block)", "unread=true"])
        }
    }

    /// The `rex` Rex installed: its server's, else the one inside Rex.app. Never a path an event named.
    static func command() -> URL? {
        var candidates = [FileManager.default.homeDirectoryForCurrentUser.appending(
            path: "Library/Application Support/com.superlogical.rex/RexServer/Versions/Current/Rex Server.app/Contents/MacOS/rex")]
        if let app = NSWorkspace.shared.urlForApplication(withBundleIdentifier: appID) {
            candidates.append(app.appending(path: "Contents/Helpers/Rex Server.rex/Contents/MacOS/rex"))
        }
        return candidates.first { FileManager.default.isExecutableFile(atPath: $0.path) }
    }

    /// The Rex app to ask about `block`, and the session the block is in.
    private static func appClient(_ rex: URL, for block: String) -> (client: String, session: String)? {
        guard let session = string(run(rex, ["session", "inspect", block, "--json"]), at: "session_id"),
              let list = run(rex, ["client", "ls", "--json"]),
              let client = appClient(in: list, showing: session)
        else { return nil }
        return (client, session)
    }

    /// From `rex client ls --json`: the Mac app attached to `session`, else any Mac app. The CLI and other
    /// devices connect to the server too, and Rex does not tell the agent's shell which app shows it.
    static func appClient(in list: Data, showing session: String) -> String? {
        struct List: Decodable {
            struct Client: Decodable {
                struct Info: Decodable { let kind: String?, platform: String? }
                let clientId: String
                let info: Info?
                let sessionIds: [String]?
            }
            let clients: [Client]
        }
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        guard let clients = try? decoder.decode(List.self, from: list).clients
            .filter({ $0.info?.kind == "app" && $0.info?.platform == "macos" })
        else { return nil }
        return (clients.first { $0.sessionIds?.contains(session) == true } ?? clients.first)?.clientId
    }

    private static func string(_ data: Data?, at path: String...) -> String? {
        guard let data, var value = try? JSONSerialization.jsonObject(with: data) else { return nil }
        for key in path {
            guard let next = (value as? [String: Any])?[key] else { return nil }
            value = next
        }
        return value as? String
    }

    /// Runs `rex` and returns what it printed, or nil and logs Rex's reason, such as Remote Control being off.
    @discardableResult
    private static func run(_ rex: URL, _ arguments: [String]) -> Data? {
        let process = Process()
        process.executableURL = rex
        // Never start a Rex server just to look for a tab, and never keep a click waiting long.
        process.arguments = ["--autostart=false", "--timeout", "3s"] + arguments
        let output = Pipe()
        let errors = Pipe()
        process.standardOutput = output
        process.standardError = errors
        do { try process.run() } catch {
            NSLog("Deskling: could not run rex: \(error.localizedDescription)")
            return nil
        }
        let printed = output.fileHandleForReading.readDataToEndOfFile()
        let reason = String(decoding: errors.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
        process.waitUntilExit()
        guard process.terminationStatus == 0 else {
            NSLog("Deskling: rex \(arguments.prefix(4).joined(separator: " ")) failed: \(reason.trimmingCharacters(in: .whitespacesAndNewlines))")
            return nil
        }
        return printed
    }
}
