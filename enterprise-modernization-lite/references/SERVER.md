# Embedded Undertow replacement (Boot 3 → 4)

For Boot 3 embedded Undertow on a Servlet application, explicitly ask Jetty (Lite default) or Tomcat. This is a tool preference, not Spring Boot's default. Keep external WAR/container and WebFlux cases separate. Boot 4.0 removes embedded Undertow support; verify exact requested release and actual runtime artifacts.

- Jetty: use `spring-boot-starter-jetty` with the relevant MVC starter (`spring-boot-starter-webmvc` in Boot 4); exclude any actual transitive Tomcat starter from the web starter or appropriate dependency. Remove Undertow starter and obsolete customizers/config only after mapping behavior. Verify resolved dependency tree and startup select Jetty, not Tomcat or Undertow.
- Tomcat: use compatible web MVC starter / Tomcat starter, remove Undertow and obsolete exclusions/customizers, confirm actual resolved runtime. Read `UNDERTOW-TOMCAT-CONVERSION.md` for candidate mappings.
- Both: inspect `server.undertow.*`, profiles, XNIO/handlers, access logs, headers, request/body/parameter limits, encoded slash, worker/IO pools, timeout semantics, health and security. Do not copy thread counts or timeout numbers across containers as if equivalent. For Jetty use exact version Boot properties and Jetty APIs; do not apply Tomcat-only properties. Use targeted A/B tests for affected behavior; report load/runtime limits not tested. Preserve shared `server.*` only where applicable. If a recipe selects Tomcat despite Jetty choice, main Agent corrects it before final build.

Official [Boot 4 migration guide](https://github.com/spring-projects/spring-boot/wiki/Spring-Boot-4.0-Migration-Guide) and target-version property appendix. The Tomcat mapping table is not a Jetty mapping.
