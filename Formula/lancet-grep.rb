class LancetGrep < Formula
  desc "ripgrep, byte for byte, on an index that is never stale"
  homepage "https://github.com/CREE1116/lancet-grep"
  version "0.1.3"
  license any_of: ["MIT", "Apache-2.0"]
  head "https://github.com/CREE1116/lancet-grep.git", branch: "main"
  depends_on "rust" => :build if build.head?

  on_macos do
    on_arm do
      url "https://github.com/CREE1116/lancet-grep/releases/download/v0.1.3/lancet-grep-v0.1.3-aarch64-apple-darwin.tar.gz"
      sha256 "c6e887aa0447067cfea01c4f8fd59d305e91fba9620bb3a6f6d07c02dae93f27"
    end
    on_intel do
      url "https://github.com/CREE1116/lancet-grep/releases/download/v0.1.3/lancet-grep-v0.1.3-x86_64-apple-darwin.tar.gz"
      sha256 "d21f7190002c2f38fd32f5d21e96858ce79c32c4eb5735e2699651dc79bcb22d"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/CREE1116/lancet-grep/releases/download/v0.1.3/lancet-grep-v0.1.3-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "5bd6b5ac6bd6c3f965b7d8d4d204afde332bbca90b59dba9fb28ac1f4da70b3c"
    end
    on_intel do
      url "https://github.com/CREE1116/lancet-grep/releases/download/v0.1.3/lancet-grep-v0.1.3-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "4905fa35ffc43ffcf1b19442b84b4467e57f70d855730042714bc8af6731ad46"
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
