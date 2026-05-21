import 'package:caredio_frontend/shared/dio/dio_client.dart';
import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:dropdown_button2/dropdown_button2.dart';
import 'package:flutter/material.dart';

class EmergencyContactCreateScreen extends StatefulWidget {
  const EmergencyContactCreateScreen({super.key});

  @override
  State<EmergencyContactCreateScreen> createState() =>
      _EmergencyContactCreateScreenState();
}

class _EmergencyContactCreateScreenState
    extends State<EmergencyContactCreateScreen> {
  final TextEditingController nameController = TextEditingController();
  final TextEditingController phoneController = TextEditingController();

  final List<String> relationOptions = ['가족', '친구', '동료', '기타'];

  String selectedRelation = '가족';

  bool get isFormValid {
    return nameController.text.trim().isNotEmpty &&
        phoneController.text.trim().isNotEmpty &&
        selectedRelation.isNotEmpty;
  }

  Future<void> createEmergencyContact() async {
    try {
      await dio.post(
        '/api/v1/emergency-contacts',
        data: {
          "contact_name": nameController.text.trim(),
          "phone_number": phoneController.text.trim(),
          "relationship": selectedRelation,
        },
      );

      if (!mounted) return;

      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text('비상 연락처가 등록되었습니다.')));

      Navigator.pop(context, true);
    } catch (e) {
      debugPrint('비상 연락처 등록 실패: $e');

      if (!mounted) return;

      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text('비상 연락처 등록에 실패했습니다.')));
    }
  }

  @override
  void initState() {
    super.initState();

    nameController.addListener(() {
      setState(() {});
    });

    phoneController.addListener(() {
      setState(() {});
    });
  }

  @override
  void dispose() {
    nameController.dispose();
    phoneController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('연락처 추가'),
        backgroundColor: AppColors.pptBackground,
      ),
      body: Container(
        color: AppColors.pptBackground,
        child: SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              children: [
                Expanded(
                  child: SingleChildScrollView(
                    child: Column(
                      children: [
                        _buildTextField(
                          label: '이름',
                          controller: nameController,
                          hintText: '이름을 입력하세요',
                        ),

                        const SizedBox(height: 20),

                        _buildRelationDropdown(),

                        const SizedBox(height: 20),

                        _buildTextField(
                          label: '전화번호',
                          controller: phoneController,
                          hintText: '전화번호를 입력하세요',
                          keyboardType: TextInputType.phone,
                        ),
                      ],
                    ),
                  ),
                ),

                SizedBox(
                  width: double.infinity,
                  height: 52,
                  child: ElevatedButton(
                    style: ButtonStyle(
                      backgroundColor: WidgetStateProperty.resolveWith((
                        states,
                      ) {
                        if (states.contains(WidgetState.disabled)) {
                          return null;
                        }

                        return AppColors.pptMain;
                      }),
                    ),
                    onPressed: isFormValid
                        ? () {
                            createEmergencyContact();
                          }
                        : null,
                    child: Text(
                      '등록',
                      style: TextStyle(
                        fontSize: 16,
                        color: isFormValid ? AppColors.pptBackground : null,
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildRelationDropdown() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          '관계',
          style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
        ),

        const SizedBox(height: 8),

        DropdownButtonFormField2<String>(
          value: selectedRelation,
          isExpanded: true,

          items: relationOptions.map((relation) {
            return DropdownMenuItem<String>(
              value: relation,
              child: Text(relation),
            );
          }).toList(),

          onChanged: (value) {
            if (value == null) return;

            setState(() {
              selectedRelation = value;
            });
          },

          decoration: InputDecoration(
            enabledBorder: OutlineInputBorder(
              borderSide: BorderSide(color: Colors.black),
            ),

            focusedBorder: OutlineInputBorder(
              borderSide: BorderSide(color: AppColors.pptSoftBlue, width: 2),
            ),

            disabledBorder: OutlineInputBorder(
              borderSide: BorderSide(color: Colors.grey),
            ),
            contentPadding: const EdgeInsets.symmetric(horizontal: 16),
          ),

          buttonStyleData: const ButtonStyleData(height: 56),

          dropdownStyleData: DropdownStyleData(
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(12),
              color: AppColors.pptBackground,
            ),
          ),

          menuItemStyleData: const MenuItemStyleData(height: 48),
        ),
      ],
    );
  }

  Widget _buildTextField({
    required String label,
    required TextEditingController controller,
    required String hintText,
    TextInputType keyboardType = TextInputType.text,
  }) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
        ),

        const SizedBox(height: 8),

        TextField(
          controller: controller,
          keyboardType: keyboardType,
          decoration: InputDecoration(
            hintText: hintText,
            enabledBorder: OutlineInputBorder(
              borderSide: BorderSide(color: Colors.black),
            ),

            focusedBorder: OutlineInputBorder(
              borderSide: BorderSide(color: AppColors.pptSoftBlue, width: 2),
            ),

            disabledBorder: OutlineInputBorder(
              borderSide: BorderSide(color: Colors.grey),
            ),
            contentPadding: const EdgeInsets.symmetric(
              horizontal: 16,
              vertical: 14,
            ),
          ),
        ),
      ],
    );
  }
}
