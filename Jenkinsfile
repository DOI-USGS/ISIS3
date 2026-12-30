// vim: ft=groovy

def NUM_CORES = 8
def errors = []

// Builds and runs the full test suite against the ISIS data areas on the
// Astro EFS mount. Every run waits for a maintainer to approve it (the
// 'Approval' stage); the gtests alone run without data or approval in GitHub
// Actions (.github/workflows/gtests.yml).

pipeline {
    // No executor or container is held while a run waits for approval.
    agent none
    options {
        buildDiscarder(logRotator(numToKeepStr: '5'))
    }

    stages {
        stage('Approval') {
            steps {
                // Only users with Build permission on this Jenkins job can
                // approve; unapproved runs are aborted after 7 days.
                timeout(time: 7, unit: 'DAYS') {
                    input message: 'Run the full ISIS test suite with ISIS data for this change?',
                          ok: 'Approve'
                }
            }
        }
        stage('Full test suite') {
            agent {
                docker {
                    image '950438895271.dkr.ecr.us-west-2.amazonaws.com/asc-jenkins'
                    registryCredentialsId 'ecr:us-west-2:Jenkins-Manager-Role'
                    registryUrl 'https://950438895271.dkr.ecr.us-west-2.amazonaws.com'
                    args '--entrypoint= -v /astro_efs:/astro_efs'
                }
            }
            // here rather than at the top level: WORKSPACE is only set on an agent
            environment {
                ISISDATA        =   '/astro_efs/isis_data'
                ISISTESTDATA    =   '/astro_efs/isis_testData'
                MALLOC_CHECK_   =   1
                ISISROOT        =   "${env.WORKSPACE}/build"
                KAKADU_HEADERS  =   '/astro_efs/kakadu_7_9'
            }
            stages {
                stage('Environment Setup') {
                    steps {
                        sh '''
                        . /home/conda/mambaforge3/etc/profile.d/conda.sh > /dev/null
                        echo "ISISROOT: ${ISISROOT}"
                        
                        conda create -y -n isis
                        conda activate isis > /dev/null
                        conda config --env --set channel_priority flexible
                        conda install -c conda-forge python=3 findutils
                        conda env update -f environment.yml --prune
                        conda activate isis
                        conda list
                        '''
                    }
                }
                stage('Build') {
                    steps {
                        sh '''
                        . /home/conda/mambaforge3/etc/profile.d/conda.sh > /dev/null
                        conda activate isis > /dev/null
                        mkdir -p build install
                        cd build
                        cmake -GNinja -DJP2KFLAG=ON  \
                              -DKAKADU_INCLUDE_DIR=${KAKADU_HEADERS} \
                              -Dpybindings=ON \
                              -DCMAKE_BUILD_TYPE=RELEASE \
                              -DCMAKE_INSTALL_PREFIX=${CONDA_PREFIX} \
                              ../isis
                        ninja -j 8 install
                        '''
                    }
                }
                stage('GTests') {
                    steps {
                        catchError(buildResult: 'FAILURE', stageResult: 'FAILURE') {
                            sh '''
                            . /home/conda/mambaforge3/etc/profile.d/conda.sh > /dev/null
                            conda activate isis > /dev/null
                            cd build
                            ctest -R '.' -E '(_app_|_unit_|_module_)' -j 8 --output-on-failure --timeout 10000
                            '''
                        }
                    }
                }
                stage('Unit Tests') {
                    steps {
                        catchError(buildResult: 'FAILURE', stageResult: 'FAILURE') {
                            sh '''
                            . /home/conda/mambaforge3/etc/profile.d/conda.sh > /dev/null
                            conda activate isis > /dev/null
                            cd build
                            ctest -R _unit_ -j 8 --output-on-failure
                            '''
                        }
                    }
                }
                stage('App Tests') {
                    steps {
                        catchError(buildResult: 'FAILURE', stageResult: 'FAILURE') {
                            sh '''
                            . /home/conda/mambaforge3/etc/profile.d/conda.sh > /dev/null
                            conda activate isis > /dev/null
                            cd build
                            ctest -R _app_ -j 8 --output-on-failure --timeout 10000
                            '''
                        }
                    }
                }
                stage('Module Tests') {
                    steps {
                        catchError(buildResult: 'FAILURE', stageResult: 'FAILURE') {
                            sh '''
                            . /home/conda/mambaforge3/etc/profile.d/conda.sh > /dev/null
                            conda activate isis > /dev/null
                            cd build
                            ctest -R _module_ -j 8 --output-on-failure --timeout 10000
                            '''
                        }
                    }
                }
                stage('Py Tests') {
                    environment {
                        PATH            =   "${env.WORKSPACE}/install/bin:${env.PATH}"
                    }
                    steps {
                        catchError(buildResult: 'FAILURE', stageResult: 'FAILURE') {
                            sh '''
                            . /home/conda/mambaforge3/etc/profile.d/conda.sh > /dev/null
                            conda activate isis > /dev/null
                            cd build
                            cd $WORKSPACE/isis/pytests 
                            pytest .

                            cd $WORKSPACE/isis/python_bindings/tests  
                            pytest .
                            '''
                        }
                    }
                }
                stage('Deploy') {
                    steps {
                        sh '''
                        echo "This is where deploy would happen."
                        '''
                    }
                }
            }
        }
    }
}
