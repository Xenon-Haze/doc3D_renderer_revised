# obj对象生成

用于模仿类似护照之类的双页证件，并生成对应的obj网格对象。

### 使用方法
运行`python fold_obj_generator.py`

### 参数设置

位于`fold_obj_generator.py`中的`sample_params`函数
```
"name": 输出obj文件名,
"width": 网格宽度,
"height": 网格高度,
"seg_x": 宽边网格数,                  # 偶数，确保中缝对齐
"seg_y": 高边网格数,
"crease_x": 折痕坐标（中间为0）,
"crease_band_half_width": 折痕宽度,
"open_angle_deg": 两页夹角（0为展平，180为完全夹紧）,
"thickness": 网格对象厚度,
"subd_levels": 细分曲面级别，用于调整网格对象表面的平滑度,
"warp_mode": 扭曲的模式，可选NONE无扭曲/CYLINDER圆柱形/SINE正弦形
"warp_strength_left": 左侧页卷曲强度,
"warp_strength_right": 右侧页卷曲强度,
"warp_freq_left": 左侧页卷曲频率,
"warp_freq_right":  右侧页卷曲频率,
"noise_amount": 微小褶皱（想完全干净就设 0）
"noise_seed": 噪声种子,
"apply_modifiers": 是否启用修正,
```
此外，可以设置全局参数
```
OUT_DIR = 输出路径
N_SAMPLES = 输出的样本数量
SEED = 随机种子
```