// Octahedral impostor: one quad shows the baked views closest to the real viewing direction.
// The quad mesh holds the centre of the model four times; everything else comes from the texture coordinates.
#ifndef OCTA_IMPOSTOR_INCLUDED
#define OCTA_IMPOSTOR_INCLUDED

#include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
#if defined(LOD_FADE_CROSSFADE)
    #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/LODCrossFade.hlsl"
#endif

TEXTURE2D(_ColorAtlas); SAMPLER(sampler_ColorAtlas);
TEXTURE2D(_NormalAtlas); SAMPLER(sampler_NormalAtlas);

CBUFFER_START(UnityPerMaterial)
    float4 _Grid; // columns, rows, views per side, pixels per view
    half4 _BaseColor;
    half _Cutoff;
CBUFFER_END

#if defined(_ONE_VIEW)
    #define VIEW_COUNT 1
#else
    #define VIEW_COUNT 3
#endif

struct Attributes
{
    float4 centreOS : POSITION;
    float2 corner : TEXCOORD0;  // -1 or 1
    float3 slot : TEXCOORD1;    // column, row, half width of a view in metres
    float2 surface : TEXCOORD2; // smoothness, metallic
    UNITY_VERTEX_INPUT_INSTANCE_ID
};

struct Varyings
{
    float4 positionCS : SV_POSITION;
    float4 view0 : TEXCOORD0;   // position on the card (-1 to 1), then its shift per unit of height
    nointerpolation float2 cell0 : TEXCOORD1;
    #if VIEW_COUNT == 3
        float4 view1 : TEXCOORD2;
        float4 view2 : TEXCOORD3;
        nointerpolation float4 cell12 : TEXCOORD4;
        nointerpolation half3 weights : TEXCOORD5;
    #endif
    nointerpolation float4 slot : TEXCOORD6; // column, row, half width, unused
    nointerpolation half2 surface : TEXCOORD7;
    nointerpolation float3 centreOS : TEXCOORD8;
    UNITY_VERTEX_INPUT_INSTANCE_ID
    UNITY_VERTEX_OUTPUT_STEREO
};

// Same formulas as bake.py.
float3 OctDecode(float2 e)
{
    float y = 1 - abs(e.x) - abs(e.y);
    float t = max(-y, 0);
    return normalize(float3(e.x - (e.x >= 0 ? t : -t), y, e.y - (e.y >= 0 ? t : -t)));
}

float2 OctEncode(float3 d)
{
    float2 e = d.xz / (abs(d.x) + abs(d.y) + abs(d.z));
    return d.y >= 0 ? e : (1 - abs(e.yx)) * float2(e.x >= 0 ? 1 : -1, e.y >= 0 ? 1 : -1);
}

void ViewBasis(float3 f, out float3 right, out float3 up)
{
    right = normalize(cross(f, abs(f.y) > 0.999 ? float3(0, 0, 1) : float3(0, 1, 0)));
    up = cross(right, f);
}

float3 CellDirection(float2 cell)
{
    return OctDecode(cell / (_Grid.z - 1) * 2 - 1);
}

// Where the ray that goes through this corner of the quad crosses the plane of a baked view.
float4 ProjectOnView(float2 cell, float3 eye, float3 ray, float halfWidth)
{
    float3 f = CellDirection(cell), right, up;
    ViewBasis(f, right, up);
    float3 hit = eye - ray * (dot(eye, f) / dot(ray, f));
    return float4(dot(hit, right), dot(hit, up), dot(ray, right) / dot(ray, f) * halfWidth, dot(ray, up) / dot(ray, f) * halfWidth) / halfWidth;
}

// eyeOS: position of the eye, relative to the centre of the model.
Varyings ImpostorVertex(Attributes input, float3 eyeOS)
{
    Varyings output = (Varyings)0;
    UNITY_SETUP_INSTANCE_ID(input);
    UNITY_TRANSFER_INSTANCE_ID(input, output);
    UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(output);

    float halfWidth = input.slot.z;
    float3 toEye = normalize(eyeOS), right, up;
    ViewBasis(toEye, right, up);
    float3 onQuad = (right * input.corner.x + up * input.corner.y) * halfWidth;
    float3 ray = onQuad - eyeOS;

    // The three grid points around the direction, and their weights.
    float2 grid = (OctEncode(toEye) * 0.5 + 0.5) * (_Grid.z - 1);
    float2 cell = min(floor(grid), _Grid.z - 2), part = grid - cell;
    float2 middle = part.x > part.y ? float2(1, 0) : float2(0, 1);
    float3 weights = float3(1 - max(part.x, part.y), abs(part.x - part.y), min(part.x, part.y));

    #if VIEW_COUNT == 3
        output.cell0 = cell;
        output.cell12 = float4(cell + middle, cell + 1);
        output.view1 = ProjectOnView(cell + middle, eyeOS, ray, halfWidth);
        output.view2 = ProjectOnView(cell + 1, eyeOS, ray, halfWidth);
        output.weights = weights;
    #else
        output.cell0 = weights.x >= max(weights.y, weights.z) ? cell : weights.y >= weights.z ? cell + middle : cell + 1;
    #endif
    output.view0 = ProjectOnView(output.cell0, eyeOS, ray, halfWidth);
    output.slot = float4(input.slot.xy, halfWidth, 0);
    output.surface = input.surface;
    output.centreOS = input.centreOS.xyz;
    output.positionCS = TransformObjectToHClip(input.centreOS.xyz + onQuad);
    return output;
}

float3 EyeFromCamera(float3 centreOS)
{
    float3 centreWS = TransformObjectToWorld(centreOS);
    float3 eyeWS = unity_OrthoParams.w > 0.5 ? centreWS - GetViewForwardDir() * 1000 : GetCameraPositionWS();
    return TransformWorldToObject(eyeWS) - centreOS;
}

struct ImpostorSurface
{
    half3 albedo;
    half3 normalOS;
    float3 positionOS;
    half alpha;
};

float2 AtlasUV(float2 position, float2 cell, float2 slot)
{
    float edge = 1 - 1 / _Grid.w; // half a pixel: never read the next view
    return ((clamp(position, -edge, edge) * 0.5 + 0.5 + cell) / _Grid.z + slot) / _Grid.xy;
}

void AddView(float4 view, float2 cell, half weight, float4 slot, inout ImpostorSurface surface)
{
    float2 uv = AtlasUV(view.xy, cell, slot.xy), dx = ddx(uv), dy = ddy(uv);
    // The height moves the picture from the baked angle to the real one. The second read corrects the first.
    float height = SAMPLE_TEXTURE2D_GRAD(_NormalAtlas, sampler_NormalAtlas, uv, dx, dy).a * 2 - 1;
    height = SAMPLE_TEXTURE2D_GRAD(_NormalAtlas, sampler_NormalAtlas, AtlasUV(view.xy + view.zw * height, cell, slot.xy), dx, dy).a * 2 - 1;
    float2 position = view.xy + view.zw * height;
    uv = AtlasUV(position, cell, slot.xy);

    half4 color = SAMPLE_TEXTURE2D_GRAD(_ColorAtlas, sampler_ColorAtlas, uv, dx, dy);
    half3 normal = SAMPLE_TEXTURE2D_GRAD(_NormalAtlas, sampler_NormalAtlas, uv, dx, dy).rgb * 2 - 1;
    float3 f = CellDirection(cell), right, up;
    ViewBasis(f, right, up);

    half amount = weight * color.a;
    surface.alpha += amount;
    surface.albedo += color.rgb * amount;
    surface.normalOS += normal * amount;
    surface.positionOS += (right * position.x + up * position.y + f * height) * slot.z * amount;
}

ImpostorSurface SampleImpostor(Varyings input)
{
    ImpostorSurface surface = (ImpostorSurface)0;
    #if VIEW_COUNT == 3
        AddView(input.view0, input.cell0, input.weights.x, input.slot, surface);
        AddView(input.view1, input.cell12.xy, input.weights.y, input.slot, surface);
        AddView(input.view2, input.cell12.zw, input.weights.z, input.slot, surface);
    #else
        AddView(input.view0, input.cell0, 1, input.slot, surface);
    #endif
    clip(surface.alpha - _Cutoff);
    #if defined(LOD_FADE_CROSSFADE)
        LODFadeCrossFade(input.positionCS);
    #endif
    surface.albedo *= _BaseColor.rgb / surface.alpha;
    surface.normalOS = normalize(surface.normalOS + half3(0, 1e-4, 0));
    surface.positionOS = surface.positionOS / surface.alpha + input.centreOS;
    return surface;
}

float DepthOf(float4 positionCS)
{
    #if UNITY_REVERSED_Z
        return positionCS.z / positionCS.w;
    #else
        return positionCS.z / positionCS.w * 0.5 + 0.5;
    #endif
}
#endif
