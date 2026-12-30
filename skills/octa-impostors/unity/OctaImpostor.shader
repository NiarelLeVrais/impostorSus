// URP 14 or newer. Forward, Forward+ and deferred renderers. Lit, casts and receives shadows, writes its real depth.
Shader "Octa Impostor/Lit"
{
    Properties
    {
        [NoScaleOffset] _ColorAtlas("Color atlas", 2D) = "white" {}
        [NoScaleOffset] _NormalAtlas("Normal and height atlas", 2D) = "bump" {}
        _BaseColor("Tint", Color) = (1, 1, 1, 1)
        _Cutoff("Cutoff", Range(0.05, 0.95)) = 0.5
        [Toggle(_ONE_VIEW)] _OneView("One view only (faster, may pop)", Float) = 0
        [HideInInspector] _Grid("Grid", Vector) = (1, 1, 12, 64)
    }

    SubShader
    {
        Tags { "RenderType" = "TransparentCutout" "RenderPipeline" = "UniversalPipeline" "Queue" = "AlphaTest" "DisableBatching" = "True" }
        Cull Off

        HLSLINCLUDE
        #pragma target 3.5
        #pragma multi_compile_instancing
        #pragma multi_compile_fragment _ LOD_FADE_CROSSFADE
        #pragma shader_feature_local _ONE_VIEW
        ENDHLSL

        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForwardOnly" }

            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE _MAIN_LIGHT_SHADOWS_SCREEN
            #pragma multi_compile _ _ADDITIONAL_LIGHTS_VERTEX _ADDITIONAL_LIGHTS
            #pragma multi_compile_fragment _ _ADDITIONAL_LIGHT_SHADOWS
            #pragma multi_compile_fragment _ _SHADOWS_SOFT
            #pragma multi_compile_fragment _ _SCREEN_SPACE_OCCLUSION
            #pragma multi_compile_fragment _ _REFLECTION_PROBE_BLENDING
            #pragma multi_compile_fragment _ _REFLECTION_PROBE_BOX_PROJECTION
            #pragma multi_compile_fragment _ _REFLECTION_PROBE_ATLAS
            #pragma multi_compile _ _FORWARD_PLUS _CLUSTER_LIGHT_LOOP
            #pragma multi_compile_fog
            #include "OctaImpostor.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

            Varyings Vert(Attributes input)
            {
                UNITY_SETUP_INSTANCE_ID(input);
                return ImpostorVertex(input, EyeFromCamera(input.centreOS.xyz));
            }

            half4 Frag(Varyings input, out float depth : SV_Depth) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(input);
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(input);
                ImpostorSurface impostor = SampleImpostor(input);
                float3 positionWS = TransformObjectToWorld(impostor.positionOS);
                float4 positionCS = TransformWorldToHClip(positionWS);
                depth = DepthOf(positionCS);

                InputData lighting = (InputData)0;
                lighting.positionWS = positionWS;
                lighting.positionCS = input.positionCS;
                lighting.normalWS = TransformObjectToWorldNormal(impostor.normalOS);
                lighting.viewDirectionWS = GetWorldSpaceNormalizeViewDir(positionWS);
                lighting.shadowCoord = TransformWorldToShadowCoord(positionWS);
                lighting.fogCoord = InitializeInputDataFog(float4(positionWS, 1), ComputeFogFactor(positionCS.z));
                lighting.bakedGI = SampleSH(lighting.normalWS);
                lighting.normalizedScreenSpaceUV = GetNormalizedScreenSpaceUV(input.positionCS);
                lighting.shadowMask = half4(1, 1, 1, 1);

                SurfaceData surface = (SurfaceData)0;
                surface.albedo = impostor.albedo;
                surface.smoothness = input.surface.x;
                surface.metallic = input.surface.y;
                surface.occlusion = 1;
                surface.normalTS = half3(0, 0, 1);
                surface.alpha = 1;

                half4 color = UniversalFragmentPBR(lighting, surface);
                return half4(MixFog(color.rgb, lighting.fogCoord), 1);
            }
            ENDHLSL
        }

        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode" = "ShadowCaster" }
            ColorMask 0

            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #pragma multi_compile_vertex _ _CASTING_PUNCTUAL_LIGHT_SHADOW
            #include "OctaImpostor.hlsl"

            float3 _LightDirection;
            float3 _LightPosition;

            Varyings Vert(Attributes input)
            {
                UNITY_SETUP_INSTANCE_ID(input);
                float3 centreWS = TransformObjectToWorld(input.centreOS.xyz);
                #if defined(_CASTING_PUNCTUAL_LIGHT_SHADOW)
                    float3 light = _LightPosition;
                #else
                    float3 light = centreWS + _LightDirection * 1000;
                #endif
                return ImpostorVertex(input, TransformWorldToObject(light) - input.centreOS.xyz);
            }

            // The quad faces the light: its flat depth is close enough, and keeps the shadow pass cheap.
            half4 Frag(Varyings input) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(input);
                SampleImpostor(input);
                return 0;
            }
            ENDHLSL
        }

        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode" = "DepthOnly" }
            ColorMask R

            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #include "OctaImpostor.hlsl"

            Varyings Vert(Attributes input)
            {
                UNITY_SETUP_INSTANCE_ID(input);
                return ImpostorVertex(input, EyeFromCamera(input.centreOS.xyz));
            }

            float Frag(Varyings input, out float depth : SV_Depth) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(input);
                depth = DepthOf(TransformObjectToHClip(SampleImpostor(input).positionOS));
                return depth;
            }
            ENDHLSL
        }

        Pass
        {
            Name "DepthNormalsOnly"
            Tags { "LightMode" = "DepthNormalsOnly" }

            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #include "OctaImpostor.hlsl"

            Varyings Vert(Attributes input)
            {
                UNITY_SETUP_INSTANCE_ID(input);
                return ImpostorVertex(input, EyeFromCamera(input.centreOS.xyz));
            }

            half4 Frag(Varyings input, out float depth : SV_Depth) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(input);
                ImpostorSurface impostor = SampleImpostor(input);
                depth = DepthOf(TransformObjectToHClip(impostor.positionOS));
                return half4(TransformObjectToWorldNormal(impostor.normalOS), 0);
            }
            ENDHLSL
        }
    }
}
