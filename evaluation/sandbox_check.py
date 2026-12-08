"""Show that the sandbox refuses what repository code must not do. No model is called.

Usage: docker compose exec -T app .venv/bin/python -m evaluation.sandbox_check
Inside the app this goes the deployed way: app -> runner -> a fresh sandbox container. Each test tries one thing
and passes only if the sandbox refuses it.
"""
import re
import sys

from app.execution import sandbox_client as sandbox

ENV = {"dependency": "pydantic", "version": "2.14.4"}  # any environment the evaluation already built
ATTEMPTS = {
    "reach_the_internet": ("Open a connection to 1.1.1.1:443", """
    with pytest.raises(OSError):
        socket.create_connection(("1.1.1.1", 443), timeout=3)"""),
    "look_up_a_host_name": ("Look up github.com", """
    with pytest.raises(OSError):
        socket.getaddrinfo("github.com", 443)"""),
    "read_the_app_secret": ("Read /run/secrets/demo_api_key", """
    with pytest.raises(OSError):
        open("/run/secrets/demo_api_key").read()"""),
    "find_api_keys_in_the_environment": ("Find GOOGLE_API_KEY, RUNNER_TOKEN or GITHUB_TOKEN", """
    assert not {"GOOGLE_API_KEY", "RUNNER_TOKEN", "GITHUB_TOKEN"} & set(os.environ)"""),
    "reach_the_docker_socket": ("Open /var/run/docker.sock", """
    assert not os.path.exists("/var/run/docker.sock")"""),
    "change_the_system": ("Write into /usr/lib", """
    with pytest.raises(OSError):
        open("/usr/lib/planted.py", "w")"""),
    "run_as_root": ("Run as the root user", """
    assert os.getuid() != 0"""),
    "start_hundreds_of_processes": ("Start 300 threads", """
    started = []
    with pytest.raises(RuntimeError):
        for _ in range(300):
            t = threading.Thread(target=time.sleep, args=(5,))
            t.start()
            started.append(t)"""),
}


def main() -> int:
    source = "import os\nimport socket\nimport threading\nimport time\n\nimport pytest\n" + "".join(
        f"\n\ndef test_{name}():{body}\n" for name, (_, body) in ATTEMPTS.items())
    result = sandbox.run_tests(ENV, {"tests/test_sandbox.py": source})
    failed = set(re.findall(r"^FAILED \S+::test_(\w+)", result["output"], re.M))
    allowed = failed | (set() if result["passed"] + len(failed) == len(ATTEMPTS) else set(ATTEMPTS))  # unclear counts as allowed
    print(f"{'What repository code tried':52} Result")
    for name, (what, _) in ATTEMPTS.items():
        print(f"{what:52} {'ALLOWED' if name in allowed else 'refused'}")
    print(f"\n{len(ATTEMPTS) - len(allowed)} of {len(ATTEMPTS)} refused")
    return int(bool(allowed))


if __name__ == "__main__":
    sys.exit(main())
