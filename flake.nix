{
  description = "agent-labs devshell: every tool the labs need (INSTALL.md has the plain-install path)";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";

  outputs =
    { self, nixpkgs }:
    let
      inherit (nixpkgs) lib;
      # x86_64-darwin is out: it no longer evaluates on the current nixpkgs.
      systems = [
        "aarch64-darwin"
        "aarch64-linux"
        "x86_64-linux"
      ];
      forAll = f: lib.genAttrs systems (s: f nixpkgs.legacyPackages.${s});

      # The one tool list. The shell, the checks and INSTALL.md's floors all follow it.
      tools =
        pkgs:
        with pkgs;
        [
          kind
          kubectl
          opentofu
          go-task
          python3
          git
          jq
          docker-client
        ]
        ++ lib.optional stdenv.hostPlatform.isDarwin colima;

      # Runs the same steps as `task lab:selftest`, minus anything that needs a cluster or the network.
      check =
        pkgs: name: script:
        pkgs.runCommand "labs-${name}" { nativeBuildInputs = tools pkgs; } ''
          cp -r ${self} src
          chmod -R u+w src
          cd src
          export HOME=$TMPDIR XDG_STATE_HOME=$TMPDIR/state
          ${script}
          touch $out
        '';
    in
    {
      # The container daemon (Colima's VM on macOS, Docker Engine on Linux and in WSL2) stays outside the shell on purpose.
      # The shell carries only the docker client, and colima on macOS to start the VM.
      devShells = forAll (pkgs: {
        default = pkgs.mkShellNoCC {
          packages = tools pkgs;
          shellHook = "echo 'next: task lab:doctor' >&2";
        };
      });

      checks = forAll (pkgs: {
        floors = check pkgs "floors" "bash lab/floors.sh";
        selftest = check pkgs "selftest" ''
          python3 -m unittest discover -s verify
          python3 -m unittest discover -s lab
          bash -n lab/up.sh lab/doctor.sh lab/floors.sh lab/runtime.sh lab/mint-kubeconfig.sh lab/down.sh modules/01-pull/narrow-view.sh
        '';
      });

      formatter = forAll (pkgs: pkgs.nixfmt);
    };
}
