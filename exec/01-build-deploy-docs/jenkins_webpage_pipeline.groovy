pipeline {
    agent any

    stages {
        stage('Checkout') {
            steps {
                git branch: 'develop', 
                    url: 'https://lab.ssafy.com/s14-final/S14P31S304.git',
                    credentialsId: 'gitlab-caredio-read' // Jenkins에 등록된 Credentials ID 확인 필요
            }
        }

        stage('Deploy Alert Page') {
            steps {
                script {
                    // 변경된 파일 목록 확인 로직
                    def changedFiles = ""
                    try {
                        changedFiles = sh(script: "git diff --name-only ${env.GIT_PREVIOUS_COMMIT ?: 'HEAD^'} ${env.GIT_COMMIT}", returnStdout: true).trim()
                    } catch (e) {
                        echo "이전 빌드 기록이 없으므로 전체 배포를 진행합니다."
                        changedFiles = "caredio_alert_page/"
                    }
                    
                    // 폴더 변경 감지 시 배포 수행
                    if (changedFiles.contains('caredio_alert_page/')) {
                        echo "caredio_alert_page 변경 감지. 배포 프로세스를 시작합니다."
                        
                        // 1. 인프라 경로 생성 (재발 방지)
                        sh 'mkdir -p infra/nginx/html/alert'
                        
                        // 2. HTML 파일 복사 (단순 HTML이므로 빌드 없이 복사만 수행)
                        sh 'cp caredio_alert_page/index.html infra/nginx/html/alert/index.html'
                        
                        currentBuild.description = "Alert Page Deployed to infra/nginx/html/alert"
                    } else {
                        echo "변경된 파일이 없어 배포를 건너뜁니다."
                    }
                }
            }
        }
    }

    post {
        success {
            echo '배포가 성공적으로 완료되었습니다.'
        }
        failure {
            echo '배포 중 오류가 발생했습니다. Console Output을 확인하세요.'
        }
    }
}
