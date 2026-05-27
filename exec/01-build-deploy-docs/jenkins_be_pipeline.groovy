import groovy.json.JsonOutput

def notifyMattermost(String status) {
  def imageApi = env.API_IMAGE ?: 'unknown'
  def imageWorker = env.CELERY_WORKER_IMAGE ?: 'unknown'
  def buildUrl = env.BUILD_URL ?: ''
  def jobName = env.JOB_NAME ?: 'unknown'
  def buildNumber = env.BUILD_NUMBER ?: 'unknown'
  def gitCommit = env.GIT_COMMIT_SHORT ?: 'unknown'

  def emoji = 'ℹ️'
  if (status == 'STARTED') {
    emoji = '🚀'
  } else if (status == 'SUCCESS') {
    emoji = '✅'
  } else if (status == 'FAILURE') {
    emoji = '❌'
  }

  def text = """${emoji} **Jenkins Build & Deploy ${status}**

| 항목 | 값 |
|---|---|
| Job | ${jobName} |
| Build | #${buildNumber} |
| Commit | ${gitCommit} |
| API Image | ${imageApi} |
| Worker Image | ${imageWorker} |
| URL | ${buildUrl} |
"""

  def payload = JsonOutput.toJson([text: text])
  writeFile file: 'mattermost_payload.json', text: payload

  withCredentials([string(credentialsId: 'mattermost-webhook', variable: 'MM_WEBHOOK_URL')]) {
    sh '''
      set +x
      curl --fail --silent --show-error \
        -X POST \
        -H "Content-Type: application/json" \
        --data-binary @mattermost_payload.json \
        "$MM_WEBHOOK_URL"
    '''
  }
}

pipeline {
  agent any

  options {
    disableConcurrentBuilds()
    quietPeriod(10)
    buildDiscarder(logRotator(numToKeepStr: '30'))
    timestamps()
    timeout(time: 30, unit: 'MINUTES')
    skipDefaultCheckout(true)
  }

  environment {
      GIT_REPO = 'https://lab.ssafy.com/s14-final/S14P31S304.git'
    
      // Jenkins workspace 기준 소스 경로
      APP_CONTEXT = 'caredio_backend'
    
      // 운영 배포 파일 위치
      DEPLOY_DIR = '/home/ubuntu/oceansbio/infra'
      DOCKERFILE_PATH = '/home/ubuntu/oceansbio/apps/Dockerfile'
      COMPOSE_FILE = 'docker-compose.yml'
      COMPOSE_PROJECT_NAME = 'oceansbio-infra'
    
      API_IMAGE_NAME = 'oceansbio-caredio-api'
      WORKER_IMAGE_NAME = 'oceansbio-caredio-worker'
    
      HEALTH_URL = 'https://api.ssafywte.site/'
      
      //   FE SBOM 생성
      FE_CONTEXT = 'caredio_frontend'
      SBOM_DIR = 'docs/sbom/ci'
      SYFT_IMAGE = 'anchore/syft:v1.44.0'
    }

  stages {
    stage('Checkout') {
      steps {
        deleteDir()
    
        checkout([
          $class: 'GitSCM',
          branches: [[name: '*/develop']],
          userRemoteConfigs: [[
            url: env.GIT_REPO,
            credentialsId: 'gitlab-caredio-read'
          ]],
          extensions: [
            [$class: 'CloneOption', shallow: true, depth: 1, noTags: true, timeout: 10]
          ]
        ])
    
        script {
          env.GIT_COMMIT_SHORT = sh(
            script: 'git rev-parse --short HEAD',
            returnStdout: true
          ).trim()
    
          env.API_IMAGE = "${env.API_IMAGE_NAME}:${env.GIT_COMMIT_SHORT}"
          env.CELERY_WORKER_IMAGE = "${env.WORKER_IMAGE_NAME}:${env.GIT_COMMIT_SHORT}"
    
          notifyMattermost('STARTED')
        }
      }
    }

    stage('Debug Workspace') {
      steps {
        sh '''
          set -eu

          echo "[Debug] WORKSPACE=$WORKSPACE"
          echo "[Debug] Current directory=$(pwd)"

          echo "[Debug] Top-level files"
          ls -la

          echo "[Debug] Dockerfiles under workspace"
          find . -maxdepth 4 -name Dockerfile -print

          echo "[Debug] Compose files under workspace"
          find . -maxdepth 4 \\( -name docker-compose.yml -o -name compose.yml \\) -print
        '''
      }
    }

    stage('Build Images') {
      steps {
        sh '''
          set -eu
    
          echo "[Build] Validate app context from Jenkins workspace"
          test -d "${APP_CONTEXT}"
    
          echo "[Build] Validate deploy Dockerfile"
          test -f "${DOCKERFILE_PATH}"
    
          echo "[Build] Search backend files"
          find "${APP_CONTEXT}" -maxdepth 3 -type f | sort | head -n 100
    
          echo "[1/2] Build API image: ${API_IMAGE}"
          docker build -f "${DOCKERFILE_PATH}" -t "${API_IMAGE}" "${APP_CONTEXT}"
          docker tag "${API_IMAGE}" "${API_IMAGE_NAME}:latest"
    
          echo "[2/2] Build Worker image: ${CELERY_WORKER_IMAGE}"
          docker build -f "${DOCKERFILE_PATH}" -t "${CELERY_WORKER_IMAGE}" "${APP_CONTEXT}"
          docker tag "${CELERY_WORKER_IMAGE}" "${WORKER_IMAGE_NAME}:latest"
        '''
      }
    }

    stage('Deploy') {
      steps {
        sh '''
          set -eu
          cd "$DEPLOY_DIR"
          COMPOSE_ENV_FILE="$DEPLOY_DIR/env/compose.env"
    
          echo "[1/3] Validate compose config"
          test -f "$COMPOSE_FILE"
          test -f "$COMPOSE_ENV_FILE"
    
          API_IMAGE="$API_IMAGE" CELERY_WORKER_IMAGE="$CELERY_WORKER_IMAGE" \
            docker compose --env-file "$COMPOSE_ENV_FILE" -p "$COMPOSE_PROJECT_NAME" -f "$COMPOSE_FILE" config >/dev/null
    
          echo "[2/3] Recreate backend containers"
          API_IMAGE="$API_IMAGE" CELERY_WORKER_IMAGE="$CELERY_WORKER_IMAGE" \
            docker compose --env-file "$COMPOSE_ENV_FILE" -p "$COMPOSE_PROJECT_NAME" -f "$COMPOSE_FILE" up -d --no-deps --force-recreate api celery-worker celery-beat
    
          echo "[3/3] Status"
          docker compose --env-file "$COMPOSE_ENV_FILE" -p "$COMPOSE_PROJECT_NAME" -f "$COMPOSE_FILE" ps api celery-worker celery-beat
        '''
      }
    }
    
    stage('Reload Nginx') {
      steps {
        sh '''
          set -eu
    
          echo "[Nginx] Validate nginx config"
          docker exec nginx nginx -t
    
          echo "[Nginx] Reload nginx to refresh upstream DNS"
          docker exec nginx nginx -s reload
          
          echo "[Nginx] Wait after reload"
          sleep 3
    
          echo "[Nginx] Check nginx can resolve api container"
          docker exec nginx sh -c "getent hosts api || true"
        '''
      }
    }
    
    stage('Health Check') {
      steps {
        sh '''
          set -eu

          max_attempts=24
          sleep_seconds=5
          attempt=1
          code="000"

          while [ "$attempt" -le "$max_attempts" ]; do
            code=$(curl -ks -o /dev/null -w "%{http_code}" "$HEALTH_URL" || true)
            echo "health attempt=${attempt}/${max_attempts} status=${code}"

            if [ "$code" = "200" ]; then
              echo "health check passed"
              exit 0
            fi

            if [ "$attempt" -lt "$max_attempts" ]; then
              sleep "$sleep_seconds"
            fi

            attempt=$((attempt + 1))
          done

          echo "health check failed after ${max_attempts} attempts"

          cd "$DEPLOY_DIR"
          docker compose -p "$COMPOSE_PROJECT_NAME" -f "$COMPOSE_FILE" ps api celery-worker || true
          docker compose -p "$COMPOSE_PROJECT_NAME" -f "$COMPOSE_FILE" logs --tail=120 api || true
          docker compose -p "$COMPOSE_PROJECT_NAME" -f "$COMPOSE_FILE" logs --tail=120 celery-worker || true
          docker compose -p "$COMPOSE_PROJECT_NAME" -f "$COMPOSE_FILE" logs --tail=120 celery-beat || true
          exit 1
        '''
      }
    }

    stage('Cleanup Old Images') {
      steps {
        sh '''
          for IMAGE_NAME in "${API_IMAGE_NAME}" "${WORKER_IMAGE_NAME}"; do
            OLD_IDS=$(docker images "${IMAGE_NAME}" --format "{{.ID}}" | awk 'NR>5' | sort -u)
            if [ -n "$OLD_IDS" ]; then
              echo "[Cleanup] Removing old ${IMAGE_NAME} images beyond latest 5"
              echo "$OLD_IDS" | xargs docker rmi -f || true
            else
              echo "[Cleanup] ${IMAGE_NAME}: nothing to remove (<=5 images present)"
            fi
          done
          docker image prune -f || true
        '''
      }
    }
  }

  post {
    success {
      script {
        notifyMattermost('SUCCESS')
      }
    }
    failure {
      script {
        notifyMattermost('FAILURE')
      }
    }
  }
}