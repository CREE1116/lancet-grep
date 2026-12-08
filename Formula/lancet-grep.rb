class LancetGrep < Formula
  desc "ripgrep, byte for byte, on an index that is never stale"
  homepage "https://github.com/CREE1116/lancet-grep"
  version "0.1.2"
  license any_of: ["MIT", "Apache-2.0"]
  head "https://github.com/CREE1116/lancet-grep.git", branch: "main"
  depends_on "rust" => :build if build.head?

  on_macos do
    on_arm do
      url "https://github.com/CREE1116/lancet-grep/releases/download/v0.1.2/lancet-grep-v0.1.2-aarch64-apple-darwin.tar.gz"
      sha256 "1712d60fdccf861f38716387dcb73f5330b13a0a980e0502ee6355b9846ed6d0"
    end
    on_intel do
      url "https://github.com/CREE1116/lancet-grep/releases/download/v0.1.2/lancet-grep-v0.1.2-x86_64-apple-darwin.tar.gz"
      sha256 "70410997a7ab4103e36f85a76565d3812d77660d412dd10354d940ee183a53cb"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/CREE1116/lancet-grep/releases/download/v0.1.2/lancet-grep-v0.1.2-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "2714ae9479019f8a4605c5ca8a72363bee446f78913eecfeeec0534a9556e311"
    end
    on_intel do
      url "https://github.com/CREE1116/lancet-grep/releases/download/v0.1.2/lancet-grep-v0.1.2-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "68560b539af5a26b13c4996a25537b561ca0507a85c63d77cd4e0e990fe57122"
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
