#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys
import cv2
import base64
import numpy as np

# Tentar carregar credenciais do arquivo .env
def load_env_credentials():
    api_key = ""
    workspace = ""
    workflow = ""
    
    env_path = ".env"
    if os.path.exists(env_path):
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, val = line.split("=", 1)
                    key = key.strip()
                    val = val.strip().strip('"').strip("'")
                    if key == "ROBOFLOW_API_KEY":
                        api_key = val
                    elif key == "ROBOFLOW_WORKSPACE":
                        workspace = val
                    elif key == "ROBOFLOW_WORKFLOW":
                        workflow = val
        except Exception as e:
            print(f"[Aviso] Erro ao carregar arquivo .env: {e}")
            
    # Fallback para variaveis de ambiente do sistema
    if not api_key:
        api_key = os.environ.get("ROBOFLOW_API_KEY", "")
    if not workspace:
        workspace = os.environ.get("ROBOFLOW_WORKSPACE", "")
    if not workflow:
        workflow = os.environ.get("ROBOFLOW_WORKFLOW", "")

    return api_key, workspace, workflow

def test_inference_sdk_installed():
    try:
        import inference_sdk
        from inference_sdk import InferenceHTTPClient
        from inference_sdk.webrtc import StreamConfig, VideoMetadata
        return True
    except ImportError:
        print("[ERRO] A biblioteca 'inference-sdk' não está instalada ou atualizada.")
        print("Instale/atualize executando: pip install -U inference-sdk")
        return False

def run_webcam(client, api_key, workspace, workflow):
    from inference_sdk.webrtc import WebcamSource, StreamConfig, VideoMetadata
    
    print("\n--- INICIANDO STREAMING VIA WEBCAM ---")
    print("[AVISO] Certifique-se de que o Dashboard principal (start_test.py) ou outra aplicação")
    print("        não está utilizando a webcam neste momento para evitar conflitos no Linux (V4L2).")
    print("Use a tecla 'q' na janela de vídeo para encerrar a sessão.")
    
    source = WebcamSource(resolution=(1280, 720))
    config = StreamConfig(
        processing_timeout=3600,             # 60 minutos
        requested_plan="webrtc-gpu-medium",  # webrtc-gpu-small, webrtc-gpu-medium, webrtc-gpu-large
        requested_region="us"                # us, eu, ap
    )
    
    session = client.webrtc.stream(
        source=source,
        workflow=workflow,
        workspace=workspace,
        image_input="image",
        config=config
    )
    
    @session.on_frame
    def show_frame(frame, metadata):
        cv2.imshow("Webcam Workflow Output - Pressione 'q' para sair", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            session.close()
            
    @session.on_data()
    def on_data(data: dict, metadata: VideoMetadata):
        print(f"Frame {metadata.frame_id}: {data}")
        
    try:
        session.run()
    except Exception as e:
        print(f"[Erro na sessão WebRTC]: {e}")
    finally:
        cv2.destroyAllWindows()

def run_rtsp(client, api_key, workspace, workflow):
    from inference_sdk.webrtc import RTSPSource, StreamConfig, VideoMetadata
    
    print("\n--- INICIANDO STREAMING VIA RTSP ---")
    default_url = "rtsp://demo.roboflow.com:8554"
    url = input(f"Digite a URL do RTSP (pressione Enter para padrão '{default_url}'): ").strip()
    if not url:
        url = default_url
        
    print(f"Conectando ao stream RTSP: {url}")
    print("Use a tecla 'q' na janela de vídeo para encerrar a sessão.")
    
    source = RTSPSource(url)
    config = StreamConfig(
        processing_timeout=3600,
        requested_plan="webrtc-gpu-medium",
        requested_region="us"
    )
    
    session = client.webrtc.stream(
        source=source,
        workflow=workflow,
        workspace=workspace,
        image_input="image",
        config=config
    )
    
    @session.on_frame
    def show_frame(frame, metadata):
        cv2.imshow("RTSP Workflow Output - Pressione 'q' para sair", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            session.close()
            
    @session.on_data()
    def on_data(data: dict, metadata: VideoMetadata):
        print(f"Frame {metadata.frame_id}: {data}")
        
    try:
        session.run()
    except Exception as e:
        print(f"[Erro na sessão WebRTC RTSP]: {e}")
    finally:
        cv2.destroyAllWindows()

def run_video_file(client, api_key, workspace, workflow):
    from inference_sdk.webrtc import VideoFileSource, StreamConfig, VideoMetadata
    
    print("\n--- INICIANDO PROCESSAMENTO DE ARQUIVO DE VÍDEO ---")
    video_path = input("Digite o caminho do arquivo de vídeo (ex: video.mp4): ").strip()
    if not video_path:
        print("[Erro] O caminho do vídeo é obrigatório.")
        return
        
    if not os.path.exists(video_path):
        print(f"[Erro] Arquivo '{video_path}' não encontrado.")
        return
        
    source = VideoFileSource(video_path, realtime_processing=False)
    
    # Permitir que o usuário decida se quer reconstruir o vídeo final ou apenas exibir as predições
    print("\nDeseja salvar o vídeo de saída com as detecções desenhadas?")
    print("1. Sim (Requer que o workflow no Roboflow retorne o frame processado)")
    print("2. Não (Apenas printar os dados de predição via terminal)")
    option = input("Escolha (1 ou 2, padrão 2): ").strip()
    
    video_output_name = None
    if option == "1":
        video_output_name = input("Qual o nome do campo de saída de vídeo no Workflow (ex: 'predictions' ou deixe vazio)? ").strip()
        if not video_output_name:
            video_output_name = "predictions"
            
    config = StreamConfig(
        stream_output=[] if video_output_name else [],
        data_output=["predictions"],
        requested_plan="webrtc-gpu-medium",
        requested_region="us"
    )
    
    session = client.webrtc.stream(
        source=source,
        workflow=workflow,
        workspace=workspace,
        image_input="image",
        config=config
    )
    
    frames = []
    
    @session.on_data()
    def on_data(data: dict, metadata: VideoMetadata):
        if video_output_name and video_output_name in data:
            timestamp_ms = metadata.pts * metadata.time_base * 1000
            img = cv2.imdecode(np.frombuffer(base64.b64decode(data[video_output_name]["value"]), np.uint8), cv2.IMREAD_COLOR)
            frames.append((timestamp_ms, metadata.frame_id, img))
            print(f"Frame {metadata.frame_id} processado com imagem.")
        else:
            print(f"Frame {metadata.frame_id} processado (Somente Dados: {data})")
            
    print("\nIniciando processamento assíncrono...")
    try:
        session.run()
    except Exception as e:
        print(f"[Erro no processamento do vídeo]: {e}")
        return
        
    if video_output_name and len(frames) > 0:
        print("Costurando frames e gerando o vídeo final 'output.mp4'...")
        frames.sort(key=lambda x: x[1])
        fps = (len(frames) - 1) / ((frames[-1][0] - frames[0][0]) / 1000) if len(frames) > 1 else 30.0
        h, w = frames[0][2].shape[:2]
        out = cv2.VideoWriter("output.mp4", cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
        for _, _, frame in frames:
            out.write(frame)
        out.release()
        print(f"[Sucesso] Vídeo salvo em output.mp4 com {len(frames)} frames rodando a {fps:.1f} FPS.")
    elif video_output_name:
        print("[Aviso] Nenhuma imagem de frame foi recebida. Verifique o nome do campo de saída de vídeo do Workflow.")

def main():
    if not test_inference_sdk_installed():
        sys.exit(1)
        
    from inference_sdk import InferenceHTTPClient
    
    api_key, workspace, workflow = load_env_credentials()

    if not api_key or not workspace or not workflow:
        print("=" * 70)
        print("[ERRO] Credenciais do Roboflow ausentes.")
        print("=" * 70)
        print("Crie um arquivo '.env' na raiz do projeto (baseado em '.env.example') com:")
        print("  ROBOFLOW_API_KEY=sua_private_api_key_aqui")
        print("  ROBOFLOW_WORKSPACE=seu_workspace_aqui")
        print("  ROBOFLOW_WORKFLOW=seu_workflow_aqui")
        print("Nunca versione a sua chave privada no repositorio.")
        print("=" * 70)
        sys.exit(1)

    print("=" * 70)
    print("          ROBOFLOW WEBRTC STREAMING CLIENT INTEGRADO")
    print("=" * 70)
    print(f"API Key:   {'***' + api_key[-4:]}")
    print(f"Workspace: {workspace}")
    print(f"Workflow:  {workflow}")
    print("=" * 70)
    
    # Inicializando cliente HTTP da Inference SDK
    client = InferenceHTTPClient.init(
        api_url="https://serverless.roboflow.com",
        api_key=api_key
    )
    
    while True:
        print("\nEscolha a fonte para o streaming WebRTC:")
        print("1. Webcam Local")
        print("2. URL de Stream RTSP")
        print("3. Arquivo de Vídeo Local (.mp4, .avi, etc.)")
        print("4. Sair")
        
        choice = input("Opção (1-4): ").strip()
        
        if choice == "1":
            run_webcam(client, api_key, workspace, workflow)
        elif choice == "2":
            run_rtsp(client, api_key, workspace, workflow)
        elif choice == "3":
            run_video_file(client, api_key, workspace, workflow)
        elif choice == "4":
            print("Saindo...")
            break
        else:
            print("Opção inválida. Tente novamente.")

if __name__ == "__main__":
    main()
