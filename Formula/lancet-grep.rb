class LancetGrep < Formula
  desc "ripgrep, byte for byte, on an index that is never stale"
  homepage "https://github.com/CREE1116/lancet-grep"
  version "0.1.1"
  license any_of: ["MIT", "Apache-2.0"]
  head "https://github.com/CREE1116/lancet-grep.git", branch: "main"
  depends_on "rust" => :build if build.head?

  on_macos do
    on_arm do
      url "https://github.com/CREE1116/lancet-grep/releases/download/v0.1.1/lancet-grep-v0.1.1-aarch64-apple-darwin.tar.gz"
      sha256 "c8b6df3ba36eb8ac3f4b49e1b602a8f2b834bd4243b0baa467d6ed88fe67245f"
    end
    on_intel do
      url "https://github.com/CREE1116/lancet-grep/releases/download/v0.1.1/lancet-grep-v0.1.1-x86_64-apple-darwin.tar.gz"
      sha256 "d1fb24964a82f353a2411bef30688d3035b47c0adb017dceab12fdb7e62dab7d"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/CREE1116/lancet-grep/releases/download/v0.1.1/lancet-grep-v0.1.1-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "717a63a74a7f1e0d168362edf44ddde9b7bf63df708f8875f6d41d83561c1a48"
    end
    on_intel do
      url "https://github.com/CREE1116/lancet-grep/releases/download/v0.1.1/lancet-grep-v0.1.1-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "be6d416a8d4f42aa934cc6c18393a3dbbfd317215f15a8b4a3e1b5ad190c9af0"
    end
  end

  def install
    if build.head?
      system "cargo", "install", *std_cargo_args
    else
      bin.install "lancet-grep"
      doc.install "README.md", "LICENSE-MIT", "LICENSE-APACHE"
    end
  end

  test do
    assert_match "lancet-grep", shell_output("#{bin}/lancet-grep --version")
  end
end
