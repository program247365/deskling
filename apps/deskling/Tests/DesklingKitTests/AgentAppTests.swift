@testable import DesklingKit
import XCTest

final class AgentAppTests: XCTestCase {
    func testOnlyAWarpSessionLinkIsEverOpened() {
        XCTAssertEqual(
            AgentApp.warpSession("warp://session/d550512df8c942dab6a54f43ee5c5d23")?.absoluteString,
            "warp://session/d550512df8c942dab6a54f43ee5c5d23")
        for bad in [nil, "", "warp://session/", "https://example.com", "warp://action/new_tab",
                    "warp://session/../x", "warp://session/abc?x=1", "file:///etc/passwd", "warp://session/é"] {
            XCTAssertNil(AgentApp.warpSession(bad), bad ?? "nil")
        }
    }

    func testTerminalIsOnlyEverAskedAboutAPlainTerminalDevice() throws {
        let script = try XCTUnwrap(AgentApp.terminalScript(tty: "/dev/ttys003"))
        XCTAssertTrue(script.contains(#"if tty of t is "/dev/ttys003" then"#))
        for bad in [nil, "", "/dev/ttys", "/dev/tty", "/dev/console", #"/dev/ttys1" & do shell script "x"#, "/dev/ttys0١"] {
            XCTAssertNil(AgentApp.terminalScript(tty: bad), bad ?? "nil")
        }
    }

    func testOnlyAPlainRexPaneIDIsEverPassedToRex() {
        XCTAssertEqual(RexApp.block("block:01a23d38-09b0-7ae5-9755-e1d2b33e7ec3"), "block:01a23d38-09b0-7ae5-9755-e1d2b33e7ec3")
        for bad in [nil, "", "block:", "01a23d38-09b0-7ae5-9755-e1d2b33e7ec3", "window:01a23d38-09b0-7ae5-9755-e1d2b33e7ec3",
                    "block:01a23d38-09b0-7ae5-9755-e1d2b33e7ec3 --server x", "block:shell", "-s block:01a23d38-09b0-7ae5-9755-e1d2b33e7ec3"] {
            XCTAssertNil(RexApp.block(bad), bad ?? "nil")
        }
    }

    func testAsksTheRexAppShowingTheSessionNotTheCLI() {
        let list = Data(#"""
        {"clients":[
          {"client_id":"client:cli","info":{"kind":"cli","platform":"macos","name":"rex"}},
          {"client_id":"client:ipad","info":{"kind":"app","platform":"ios"},"session_ids":["session:a"]},
          {"client_id":"client:other-mac","info":{"kind":"app","platform":"macos"},"session_ids":["session:b"]},
          {"client_id":"client:this-mac","info":{"kind":"app","platform":"macos","label":"kmini"},"session_ids":["session:b","session:a"]},
          {"client_id":"client:bare","principal":{"kind":"peer"}}
        ]}
        """#.utf8)
        XCTAssertEqual(RexApp.appClient(in: list, showing: "session:a"), "client:this-mac")
        XCTAssertEqual(RexApp.appClient(in: list, showing: "session:z"), "client:other-mac", "any Mac app beats none")
        XCTAssertNil(RexApp.appClient(in: Data(#"{"clients":[{"client_id":"client:cli","info":{"kind":"cli"}}]}"#.utf8), showing: "session:a"))
        XCTAssertNil(RexApp.appClient(in: Data("not json".utf8), showing: "session:a"))
    }
}
