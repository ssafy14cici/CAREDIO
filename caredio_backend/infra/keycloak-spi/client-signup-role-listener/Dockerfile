FROM maven:3.9-eclipse-temurin-17 AS builder

WORKDIR /build
COPY pom.xml .
COPY src ./src
RUN mvn -q clean package

FROM quay.io/keycloak/keycloak:25.0.6

COPY --from=builder /build/target/client-signup-role-listener-1.0.0.jar /opt/keycloak/providers/client-signup-role-listener.jar
RUN /opt/keycloak/bin/kc.sh build
