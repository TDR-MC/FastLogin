# FastLogin build inputs and provenance

This candidate source build targets immutable Velocity API 4.3.1 and Java 25 for Minecraft26.3. Runtime build45,
the proxy patch and AuthMe6.0.1 integration require separate acceptance. The previous runtime target remains26.1.2/build605. The version and SHA-256
locks in [BUILD_INPUTS.json](BUILD_INPUTS.json) record the inputs used for this source build. They do not establish
Minecraft 26.3 runtime compatibility or physical AuthMe login acceptance.

## How the build gate works

1. Maven resolves the complete dependency graph to `*/target/dependency-tree.txt`.
2. `scripts/verify-build-inputs.py --resolve` creates temporary Maven POM batches from `BUILD_INPUTS.json`.
   Each batch contains a coordinate (`groupId:artifactId`) once, so Maven cannot reject duplicate declarations or
   mediate away another locked version. Every locked version is requested exactly once across the batches; the first
   failed batch stops the gate. The fixed dependency-plugin 3.7.0 resolves only the locked JAR/POM inputs with transitive
   dependencies excluded, and the existing hash/tree checks then verify them all. This step does not compile FastLogin
   sources or execute its annotation processors. The focused construction regression runs with
   `python3 -B -m unittest discover -s scripts/tests -p test_verify_build_inputs.py`.
3. The verifier compares each resolved graph with `docs/dependency-tree/*.txt`, verifies SHA-256
   for every locked JAR and POM (both Maven's base alias and timestamped file where the coordinate remains a SNAPSHOT), verifies the exact
   `sqlite-jdbc` 3.53.4.0 JAR/POM, and verifies the four vendored system-scope JARs.
4. The full Maven test/package phase runs only after the lock passes. The parent POM fixes the archive entry timestamp
   for this fork build; two clean source copies produced byte-identical Core, Bukkit, Bungee, and Velocity JARs under
   Java 25.0.3 and the same locked Maven repository. GitHub workflows pin each Action to a full commit
   SHA. Maven Build has `contents: read`; CodeQL has `contents: read` plus `security-events: write` for SARIF upload.
   Neither workflow has `contents: write`. Both support manual `workflow_dispatch` runs on `main`.

The repository's GitHub Dependency Graph is disabled, so CI does not submit a dependency snapshot or request a
repository write token. The committed graph and checksum gate are the source-build evidence.

The lock closes the first-resolution gap left by `--no-snapshot-updates`: a fresh runner may resolve a different
SNAPSHOT, but it fails before tests or packaging. An intentional dependency update requires an explicit lock refresh,
source review, clean build, and compatibility checks. The checksum gate detects changed bytes, not malicious bytes that
were already present when the lock was created.

Run the same gate locally with Maven 3.9.11 and Java 25:

```sh
mvn dependency:tree -DoutputFile=target/dependency-tree.txt --batch-mode --no-snapshot-updates --strict-checksums
python3 scripts/verify-build-inputs.py --resolve
mvn package --batch-mode --no-snapshot-updates --strict-checksums
```

For an isolated Maven repository, add `-Dmaven.repo.local=/path/to/repo` to every Maven command and pass
`--maven-repo /path/to/repo` to the Python verifier.

## Input origins

| Input | Resolved source | Provenance boundary |
| --- | --- | --- |
| Geyser and Floodgate SNAPSHOTs | OpenCollab Maven repositories declared in `core/pom.xml` and related module POMs | Exact timestamp and bytes in `BUILD_INPUTS.json`; publisher signature is not independently verified |
| Velocity API4.3.1 and Brigadier1.0.0-20261110.144108-12 | PaperMC Maven repository declared in `velocity/pom.xml` | Immutable API release plus exact Brigadier timestamp; changed API transitive JAR/POM hashes included; not runtime acceptance |
| BungeeCord SNAPSHOTs | CodeMC Maven repository declared in `bungee/pom.xml` | Exact timestamp and bytes; legacy Bungee module is outside the TDR runtime compatibility promise |
| CraftAPI SNAPSHOT | CodeMC repository declared in `core/pom.xml` | Exact timestamp and bytes |
| sqlite-jdbc | Maven Central, exact version 3.53.4.0 | Provided dependency; the runtime may supply a different driver |
| `bukkit/lib/CrazyCore v10.7.7.jar` | Inherited Git-tracked binary, added in upstream history at `f8c10d68` | Original distributor URL/signature is not retained |
| `bukkit/lib/CrazyLogin v7.23.2.jar` | Inherited Git-tracked binary, added in upstream history at `f8c10d68` | Original distributor URL/signature is not retained |
| `bukkit/lib/UltraAuth v2.1.2.jar` | Inherited Git-tracked binary, added in upstream history at `a02acd2d` | Original distributor URL/signature is not retained |
| `bungee/lib/BungeeAuth-1.4.jar` | Inherited Git-tracked binary, added in upstream history at `426b458a` | Original distributor URL/signature is not retained |

The system-scope JARs are retained only for inherited legacy adapter compilation. They are not proof those adapters are
safe or compatible with the live TDR stack. Their exact hashes are in `BUILD_INPUTS.json`; replacing them needs a
separate provenance and compatibility review.

## 26.3 candidate check — 10 November 2026

No Java protocol adapter changed during the API upgrade. Existing premium HMAC/binding tests and Velocity
configuration-event, reserved-name and durable backend-ACK regressions pass against 4.3.1 (23 focused tests).
Maven produced Core, Bukkit and Velocity artifacts as 1.12.0-tdr.4-SNAPSHOT. The checksum/graph verifier passed 114 inputs.
This is a targeted source-build check, not a new two-build reproducibility or physical login claim. Bukkit compiles against Paper API 26.3/build 248;
25 focused backend tests also pass. The 48 distinct focused tests
cover core+proxy+backend units; the combined 26.3 backend connection contract still needs integration acceptance.

Primary API inputs: [Velocity 4.3.1 POM](https://repo.papermc.io/repository/maven-public/com/velocitypowered/velocity-api/4.3.1/velocity-api-4.3.1.pom),
[Velocity 4.3.1 source](https://github.com/PaperMC/Velocity/tree/300f5d0823691c8c8bace0c91714c63ab52e0b77),
[Brigadier metadata](https://repo.papermc.io/repository/maven-public/com/velocitypowered/velocity-brigadier/1.0.0-SNAPSHOT/maven-metadata.xml).

### DEV integration CI,10.11.2026

Both Maven Build and CodeQL run for pushes and PRs targeting `dev` as well as
`main`. `.java-version` requests Temurin `25.0.3+9.0.LTS`, the full version
normalization exposed by setup-java v4 for this published build. The shorter
`25.0.3+9` request did not match that available build in CI. The Temurin vendor
and pinned Actions are unchanged; the local release admission records the actual
compiler vendor/build separately.
No workflow receives a deployment credential or restarts a server. Stable `main`
does not update parked PROD. Existing checksum and test steps are unchanged.

CI installs Apache Maven3.9.11 into a runner-owned temporary directory from
the exact Maven Central archive, verified against its pinned publisher SHA512.
The runner's changing system Maven is not the build contract. The same fixed
Maven is used for graph resolution, input admission, native package and CodeQL.
No system package installation or deployment credential is involved.
Python regressions use `-B` to keep generated bytecode out of license scanning.

### Удаление obsolete ProtocolSupport adapter,10.11.2026

Modern TDR26.3 fork больше не включает standalone ProtocolSupport integration.
Standalone Bukkit сохраняет ProtocolLib path; Velocity и остальные proxy/auth
hooks не меняются. Удалены только два ProtocolSupport listener/source класса,
их startup branch/import, provided dependency и softdepend declaration.
Публичный BukkitLoginSession constructor сохранён для совместимости API.

Native package в CI на bd7adff остановился на недоступном
`com.github.ProtocolSupport:ProtocolSupport:master-66b494a8dd-1`; graph и114
curated input checks перед этим прошли. На10.11 exact JitPack POM/JAR отвечали404.
[Официальный source commit](https://github.com/ProtocolSupport/ProtocolSupport/commit/66b494a8dd1e3e17bdc6a6d6b5535fe1013e973f)
датирован14.04.2021, а [upstream README](https://github.com/ProtocolSupport/ProtocolSupport)
описывает Spigot/Paper1.18.2. Это не подтверждённый adapter для26.3.
Непроверенный локальный cache не переносился и не добавлялся в vendor inputs.

Expected Bukkit dependency tree меняется ровно удалением одной ProtocolSupport
строки. `BUILD_INPUTS.json`, остальные graph rows, repositories и CI/checksum
gates сохраняются. Полный native recipe выше остаётся обязательным; отсутствие
этой legacy dependency само по себе не означает успешный package или runtime.

После удаления полный native recipe прошёл на Maven3.9.11 и Microsoft
JDK25.0.3: clean dependency tree, два resolver regression tests,114 checksum
checks и `mvn package` со всеми обычными license/checkstyle/test gates.
Surefire обнаружил66 tests:65 выполнены успешно, один существующий core test
остался skipped. Все четыре reactor modules собраны; stale ProtocolSupport
classes отсутствуют в полученных JAR. Hosted CI после публикации source commit
и26.3 runtime acceptance проверяются отдельно. Local `clean` перед первым
шагом нужен после удаления source classes; свежий CI checkout уже не содержит
прежних target outputs.

## Paper 26.4 source check — 8 December 2026

The opt-in `paper-26.4-candidate` profile compiles and tests the Bukkit module
against the provided Paper API `26.4.build.50-alpha`. Maven writes its Bukkit
outputs to `bukkit/target/paper-26.4-candidate`. The normal build selects Paper
API `26.3.build.248-stable` and uses the existing checked-in dependency lock.

Run the candidate check with Maven 3.9.11 and Java 25.

```sh
mvn -Ppaper-26.4-candidate -pl bukkit -am --batch-mode --no-snapshot-updates --strict-checksums test
```

All 27 Bukkit tests and 20 Core tests passed. One existing Core test was
skipped. This check covers the Java API and unit tests. Runtime admission still
requires the locked 26.4 build inputs, the exact backend and proxy binaries, and
integrated premium and AuthMe login tests with a vanilla 26.4 client.
[Paper 26.4 build 50 API POM](https://repo.papermc.io/repository/maven-public/io/papermc/paper/paper-api/26.4.build.50-alpha/paper-api-26.4.build.50-alpha.pom)

## Minecraft 26.4.1 candidate

Use the opt-in Maven profile below to compile Bukkit against Paper API
`26.4.1.build.78-alpha` and Velocity against the stable `4.4.1` API. Both
modules write under `target/mc-26.4.1-candidate`. The default build still uses
the original 26.3 graph. Run from a Git checkout to populate the commit
identifier in the plugin descriptor.

```sh
mvn -Pmc-26.4.1-candidate dependency:tree -DoutputFile=target/mc-26.4.1-candidate/dependency-tree.txt --batch-mode --no-snapshot-updates --strict-checksums
python3 -B scripts/verify-build-inputs.py --mc-26.4.1 --resolve
mvn -Pmc-26.4.1-candidate package --batch-mode --no-snapshot-updates --strict-checksums
python3 -B scripts/verify-build-inputs.py --mc-26.4.1
```

The candidate writes and verifies the dependency trees of all four modules under
`target/mc-26.4.1-candidate` without replacing the default dependency trees.
The check retains the base input pins and adds [eight changed artifacts](BUILD_INPUTS.26.4.1.json).
It verifies the new Bukkit and Velocity trees and the original Core and Bungee
trees. The [Paper API](https://repo.papermc.io/repository/maven-public/io/papermc/paper/paper-api/26.4.1.build.78-alpha/)
is pinned to the digest in Paper build 78. The
[Velocity API](https://repo.papermc.io/repository/maven-public/com/velocitypowered/velocity-api/4.4.1/)
is also pinned by the Maven validation task. The source profile does not
change premium claim settings or enable automatic registration. Testing the
proxy with real Microsoft sessions remains a separate integration step.

### PlaceholderAPI availability in CI

Both CI workflows check the optional Bukkit compile input
`me.clip:placeholderapi:2.11.6` before Maven uses it. The original Maven server
returned HTTP 522 during dependency collection. Existing verified artifacts
stay in place. On a cold cache the CI script fetches the
[official Modrinth release](https://modrinth.com/plugin/placeholderapi/version/vkuwyUC6)
and the [mirrored Maven POM](https://repo.minebench.de/me/clip/placeholderapi/2.11.6/placeholderapi-2.11.6.pom).
The JAR is a distinct publication of 2.11.6. Both publications have identical
`PlaceholderExpansion` and `PlaceholderHook` class bytes. The mirror POM uses LF.
The script verifies its bytes, restores CRLF and checks the original POM hash
before placing it into the Maven cache. All accepted SHA-256 values are in
[scripts/prepare_placeholderapi.py](../scripts/prepare_placeholderapi.py).

The bootstrap has no Maven mirror registration, no transitive dependency
resolution and no overwrite path. An unexpected cached or downloaded digest
fails the build. Run `python3 -B scripts/prepare_placeholderapi.py` before
the Maven commands above for a cold CI-style cache. Use `--offline` to check
existing inputs without downloading. PlaceholderAPI remains a provided,
optional dependency with transitive dependencies excluded.
