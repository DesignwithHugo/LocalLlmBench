import XCTest
@testable import BenchCore

/// Same cases as tests/test_app_safety.py, so the app and the bench agree on what may be downloaded.
final class ModelSourceTests: XCTestCase {
    func testAllowed() {
        for m in ["qwen3-8b", "unsloth/Qwen4-35B-A3B-GGUF", "lmstudio-community/gemma-4-12b-it-MLX-8bit",
                  "https://huggingface.co/unsloth/Qwen4-GGUF", "https://huggingface.co/unsloth/Qwen4-GGUF/blob/main/x.gguf"] {
            XCTAssertTrue(ModelSource.isAllowed(m, quantization: "Q8_0"), m)
        }
    }

    func testRefused() {
        for m in ["https://evil.example/x/y", "http://huggingface.co/a/b", "https://huggingface.co.evil.example/a/b",
                  "https://huggingface.co/a", "file:///etc/passwd", "../../x", "/Users/x/model", "a/b/c", "a b", "",
                  "a;rm -rf ~", "$(curl x)", "https://huggingface.co/../a/b"] {
            XCTAssertFalse(ModelSource.isAllowed(m), m)
        }
        XCTAssertFalse(ModelSource.isAllowed("a/b", quantization: "Q8_0; rm"))
    }
}
