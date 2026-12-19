# Stage 1: Builder (установка native-утилит и подготовка окружения)
FROM ubuntu:22.04 AS builder
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    openjdk-11-jre-headless \
    python3 \
    python3-pip \
    libsnappy1v5 \
    libgomp1 \
    zlib1g \
    && pip3 install --no-cache-dir numpy pandas pyyaml \
    && rm -rf /var/lib/apt/lists/*

# Stage 2: Minimal Production Runtime Image
FROM ubuntu:22.04
ENV DEBIAN_FRONTEND=noninteractive
COPY --from=builder /usr /usr
COPY --from=builder /lib /lib
COPY --from=builder /etc/ssl /etc/ssl

# Настройка JVM для строгих контейнерных лимитов cgroups (защита от OOM)
ENV JAVA_HOME=/usr/lib/jvm/java-11-jre-headless
ENV JAVA_OPTS="-XX:+UseContainerSupport -XX:MaxRAMPercentage=75.0"
ENV SPARK_EXECUTOR_MEMORY="16g"
ENV SPARK_EXECUTOR_MEMORY_OVERHEAD="8g"

WORKDIR /opt/bigdata
CMD ["sh", "-c", "java -XX:+PrintFlagsFinal -version 2>&1 | grep -E 'UseContainerSupport|MaxRAMPercentage' && sleep infinity"]
